"""Smart Resource Redistribution with aggregate donor safety and constraint validation."""

from datetime import date
import math
import sqlite3

from app.config import Settings, get_settings
from app.models.analytics import (
    RedistributionListResponse,
    RedistributionOrderOut,
    RedistributionProposalPreview,
    StockoutForecastItem,
)
from app.services.forecasting import compute_stockout_forecasts

ACTIVE_MANUAL_PROPOSAL_STATUSES = (
    "proposed",
    "approved",
    "in_transit",
    "failed_delivery",
    "return_in_transit",
)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return round(2.0 * r * math.asin(math.sqrt(a)), 2)


def estimate_transit_days(distance_km: float) -> float:
    """Estimate road transit + dispatch time in days."""
    return round(distance_km / 50.0 / 8.0 + 0.5, 2)


def get_aggregate_unreserved_usable(
    conn: sqlite3.Connection,
    facility_id: str,
    medicine_id: str,
    today_str: str,
) -> int:
    """Sum unreserved quantity across ALL unexpired batches of (facility_id, medicine_id)."""
    row = conn.execute(
        """
        SELECT COALESCE(SUM(quantity_on_hand - reserved_quantity), 0) AS usable
        FROM inventory_batches
        WHERE facility_id = ? AND medicine_id = ? AND expiry_date > ?
        """,
        (facility_id, medicine_id, today_str),
    ).fetchone()
    return int(row["usable"]) if row else 0


def validate_transfer_constraints(
    conn: sqlite3.Connection,
    source_facility_id: str,
    target_facility_id: str,
    medicine_id: str,
    source_batch_id: str,
    quantity: int,
    is_manual_override: bool = False,
    donor_min_protected_qty: int | None = None,
    as_of_date: date | None = None,
    settings: Settings | None = None,
) -> tuple[bool, str, float, float]:
    """Validate all safety, cold-chain, distance, transit, and shelf-life constraints.

    Returns (is_valid, reason, distance_km, estimated_transit_days).
    """
    cfg = settings or get_settings()
    today = as_of_date or date.today()
    today_str = today.isoformat()

    if source_facility_id == target_facility_id:
        return False, "Source and target facilities must be different.", 0.0, 0.0

    src_fac = conn.execute("SELECT * FROM facilities WHERE id = ?", (source_facility_id,)).fetchone()
    dst_fac = conn.execute("SELECT * FROM facilities WHERE id = ?", (target_facility_id,)).fetchone()
    med = conn.execute("SELECT * FROM medicines WHERE id = ?", (medicine_id,)).fetchone()
    batch = conn.execute("SELECT * FROM inventory_batches WHERE id = ?", (source_batch_id,)).fetchone()

    if not src_fac or not dst_fac or not med or not batch:
        return False, "Facility, medicine, or source batch not found.", 0.0, 0.0

    if batch["facility_id"] != source_facility_id or batch["medicine_id"] != medicine_id:
        return False, "Source batch does not belong to source facility and medicine.", 0.0, 0.0

    batch_available = int(batch["quantity_on_hand"]) - int(batch["reserved_quantity"])
    if batch_available < quantity:
        return False, f"Insufficient unreserved stock in batch ({batch_available} available, {quantity} requested).", 0.0, 0.0

    days_to_exp = (date.fromisoformat(batch["expiry_date"]) - today).days
    if days_to_exp <= 0:
        return False, "Source batch is already expired.", 0.0, 0.0

    if int(med["requires_cold_chain"]) == 1:
        if int(src_fac["has_cold_chain"]) != 1 or int(dst_fac["has_cold_chain"]) != 1:
            return False, "Cold-chain incompatibility at donor or recipient facility.", 0.0, 0.0

    dist_km = haversine_km(
        float(src_fac["latitude"]),
        float(src_fac["longitude"]),
        float(dst_fac["latitude"]),
        float(dst_fac["longitude"]),
    )
    max_dist = cfg.max_cold_chain_km if int(med["requires_cold_chain"]) == 1 else cfg.max_transfer_km
    if dist_km > max_dist:
        return False, f"Distance {dist_km} km exceeds maximum allowed {max_dist} km.", dist_km, 0.0

    transit_days = estimate_transit_days(dist_km)
    usable_days_at_recipient = days_to_exp - transit_days - cfg.receiving_inspection_days
    if usable_days_at_recipient < cfg.min_usable_days_at_recipient:
        return (
            False,
            f"Remaining shelf life after transit/inspection ({usable_days_at_recipient:.1f}d) is below minimum {cfg.min_usable_days_at_recipient}d.",
            dist_km,
            transit_days,
        )

    forecasts = compute_stockout_forecasts(conn, medicine_id=medicine_id, as_of_date=today)
    fc_map = {f.facility_id: f for f in forecasts}
    src_fc = fc_map.get(source_facility_id)
    dst_fc = fc_map.get(target_facility_id)

    if not dst_fc or dst_fc.data_status == "no_data" or (dst_fc.predicted_daily_demand or 0.0) <= 0:
        return False, "Recipient facility has no active consumption demand for safe absorption.", dist_km, transit_days

    max_absorbable = int(math.floor(float(dst_fc.predicted_daily_demand or 0.0) * usable_days_at_recipient))
    if quantity > max_absorbable:
        return (
            False,
            f"Transfer quantity ({quantity}) exceeds recipient safe absorption before expiry ({max_absorbable}).",
            dist_km,
            transit_days,
        )

    aggregate_usable = get_aggregate_unreserved_usable(conn, source_facility_id, medicine_id, today_str)

    if is_manual_override:
        if donor_min_protected_qty is None or donor_min_protected_qty < 0:
            return False, "Manual override requires a non-negative donor_min_protected_qty.", dist_km, transit_days
        if aggregate_usable - quantity < donor_min_protected_qty:
            return (
                False,
                f"Transfer violates manual protected floor ({aggregate_usable} - {quantity} < {donor_min_protected_qty}).",
                dist_km,
                transit_days,
            )
    else:
        if not src_fc or src_fc.data_status == "no_data":
            return False, "Donor has no consumption history; automatic transfer prohibited.", dist_km, transit_days
        d_src = float(src_fc.predicted_daily_demand or 0.0)
        ss_src = int(src_fc.safety_stock or 0)
        rop_src = int(src_fc.reorder_point or 0)
        donor_min_required = max(ss_src, rop_src, int(math.ceil(d_src * int(src_fac["lead_time_days"]) + ss_src)))
        if aggregate_usable - quantity < donor_min_required:
            return (
                False,
                f"Transfer would reduce donor aggregate stock below protected floor ({donor_min_required}).",
                dist_km,
                transit_days,
            )

    return True, "Valid", dist_km, transit_days


def generate_redistribution_view(
    conn: sqlite3.Connection,
    facility_id: str | None = None,
    as_of_date: date | None = None,
    settings: Settings | None = None,
) -> RedistributionListResponse:
    """Compute safe automated proposals alongside persisted redistribution orders."""
    cfg = settings or get_settings()
    today = as_of_date or date.today()
    today_str = today.isoformat()

    forecasts = compute_stockout_forecasts(conn, as_of_date=today)
    fc_map: dict[tuple[str, str], StockoutForecastItem] = {
        (f.facility_id, f.medicine_id): f for f in forecasts
    }

    fac_rows = {r["id"]: r for r in conn.execute("SELECT * FROM facilities").fetchall()}
    med_rows = {r["id"]: r for r in conn.execute("SELECT * FROM medicines").fetchall()}

    # Committed inbound transfers per (target_facility_id, medicine_id)
    inbound_rows = conn.execute(
        """
        SELECT target_facility_id, medicine_id, COALESCE(SUM(quantity), 0) AS qty
        FROM redistribution_orders
        WHERE status IN ('approved', 'in_transit')
        GROUP BY target_facility_id, medicine_id
        """
    ).fetchall()
    inbound_map = {(r["target_facility_id"], r["medicine_id"]): int(r["qty"]) for r in inbound_rows}

    # Open POs per (facility_id, medicine_id)
    po_rows = conn.execute(
        """
        SELECT facility_id, medicine_id, COALESCE(SUM(recommended_qty), 0) AS qty
        FROM procurement_orders
        WHERE status IN ('approved', 'ordered')
        GROUP BY facility_id, medicine_id
        """
    ).fetchall()
    po_map = {(r["facility_id"], r["medicine_id"]): int(r["qty"]) for r in po_rows}

    # Unexpired batches ordered by FEFO
    batch_rows = conn.execute(
        """
        SELECT * FROM inventory_batches
        WHERE expiry_date > ? AND (quantity_on_hand - reserved_quantity) > 0
        ORDER BY expiry_date ASC
        """,
        (today_str,),
    ).fetchall()

    # Working pools to prevent double-allocating batches, donor surplus, or recipient need
    donor_usable_pool: dict[tuple[str, str], int] = {}
    for (f_id, m_id), fc in fc_map.items():
        donor_usable_pool[(f_id, m_id)] = fc.usable_stock

    recipient_need_pool: dict[tuple[str, str], int] = {}
    for (f_id, m_id), fc in fc_map.items():
        if fc.data_status == "no_data" or (fc.predicted_daily_demand or 0.0) <= 0:
            recipient_need_pool[(f_id, m_id)] = 0
            continue
        d_hat = float(fc.predicted_daily_demand or 0.0)
        ss = int(fc.safety_stock or 0)
        rop = int(fc.reorder_point or 0)
        net_pos = fc.usable_stock + inbound_map.get((f_id, m_id), 0) + po_map.get((f_id, m_id), 0)
        if net_pos <= rop + int(math.ceil(d_hat * 7)):
            target_stock = int(math.ceil(d_hat * (fc.lead_time_days + 21) + ss))
            recipient_need_pool[(f_id, m_id)] = max(0, target_stock - net_pos)
        else:
            recipient_need_pool[(f_id, m_id)] = 0

    batch_avail_pool = {b["id"]: int(b["quantity_on_hand"]) - int(b["reserved_quantity"]) for b in batch_rows}

    crit_weight = {"V": 3.0, "E": 2.0, "N": 1.0}
    candidates: list[tuple[float, dict[str, object]]] = []

    for b in batch_rows:
        s_fac_id = b["facility_id"]
        m_id = b["medicine_id"]
        src_fc = fc_map.get((s_fac_id, m_id))
        if not src_fc or src_fc.data_status == "no_data":
            continue  # Never auto-propose for no_data donors

        s_fac = fac_rows[s_fac_id]
        med = med_rows[m_id]
        d_src = float(src_fc.predicted_daily_demand or 0.0)
        ss_src = int(src_fc.safety_stock or 0)
        rop_src = int(src_fc.reorder_point or 0)
        donor_min_required = max(ss_src, rop_src, int(math.ceil(d_src * int(s_fac["lead_time_days"]) + ss_src)))
        donor_surplus = max(0, donor_usable_pool.get((s_fac_id, m_id), 0) - donor_min_required)
        if donor_surplus < cfg.min_transfer_qty:
            continue

        days_to_exp = (date.fromisoformat(b["expiry_date"]) - today).days
        for t_fac_id, t_fac in fac_rows.items():
            if t_fac_id == s_fac_id:
                continue
            if recipient_need_pool.get((t_fac_id, m_id), 0) < cfg.min_transfer_qty:
                continue
            if int(med["requires_cold_chain"]) == 1 and (int(s_fac["has_cold_chain"]) != 1 or int(t_fac["has_cold_chain"]) != 1):
                continue

            dist_km = haversine_km(
                float(s_fac["latitude"]), float(s_fac["longitude"]),
                float(t_fac["latitude"]), float(t_fac["longitude"]),
            )
            max_dist = cfg.max_cold_chain_km if int(med["requires_cold_chain"]) == 1 else cfg.max_transfer_km
            if dist_km > max_dist:
                continue

            transit_days = estimate_transit_days(dist_km)
            usable_days = days_to_exp - transit_days - cfg.receiving_inspection_days
            if usable_days < cfg.min_usable_days_at_recipient:
                continue

            dst_fc = fc_map.get((t_fac_id, m_id))
            d_dst = float(dst_fc.predicted_daily_demand or 0.0) if dst_fc else 0.0
            if d_dst <= 0:
                continue

            max_absorb = int(math.floor(d_dst * usable_days))
            if max_absorb < cfg.min_transfer_qty:
                continue

            score = crit_weight.get(med["criticality"], 1.0) * 100.0 - 0.1 * dist_km + (1000.0 / max(days_to_exp, 1))
            candidates.append(
                (
                    score,
                    {
                        "batch": b,
                        "s_fac_id": s_fac_id,
                        "t_fac_id": t_fac_id,
                        "m_id": m_id,
                        "donor_min_required": donor_min_required,
                        "dist_km": dist_km,
                        "transit_days": transit_days,
                        "usable_days": usable_days,
                        "max_absorb": max_absorb,
                    },
                )
            )

    candidates.sort(key=lambda x: x[0], reverse=True)
    proposals: list[RedistributionProposalPreview] = []

    for _score, c in candidates:
        b = c["batch"]
        b_id = b["id"]  # type: ignore[index]
        s_fac_id = str(c["s_fac_id"])
        t_fac_id = str(c["t_fac_id"])
        m_id = str(c["m_id"])
        donor_min_req = int(c["donor_min_required"])

        if facility_id and facility_id not in (s_fac_id, t_fac_id):
            continue

        donor_surplus = max(0, donor_usable_pool[(s_fac_id, m_id)] - donor_min_req)
        rec_need = recipient_need_pool[(t_fac_id, m_id)]
        b_avail = batch_avail_pool[b_id]
        qty = min(donor_surplus, rec_need, b_avail, int(c["max_absorb"]))
        if qty < cfg.min_transfer_qty:
            continue

        donor_usable_pool[(s_fac_id, m_id)] -= qty
        recipient_need_pool[(t_fac_id, m_id)] -= qty
        batch_avail_pool[b_id] -= qty

        med = med_rows[m_id]
        s_fac = fac_rows[s_fac_id]
        t_fac = fac_rows[t_fac_id]
        savings = round(qty * float(med["unit_cost_usd"]), 2)

        proposals.append(
            RedistributionProposalPreview(
                source_facility_id=s_fac_id,
                source_facility_name=s_fac["name"],
                target_facility_id=t_fac_id,
                target_facility_name=t_fac["name"],
                medicine_id=m_id,
                medicine_name=med["name"],
                source_batch_id=b_id,
                lot_number=b["lot_number"],  # type: ignore[index]
                expiry_date=b["expiry_date"],  # type: ignore[index]
                recommended_qty=qty,
                donor_aggregate_usable=donor_usable_pool[(s_fac_id, m_id)] + qty,
                donor_min_required=donor_min_req,
                recipient_need=rec_need,
                distance_km=float(c["dist_km"]),
                estimated_transit_days=float(c["transit_days"]),
                usable_days_at_recipient=round(float(c["usable_days"]), 1),
                estimated_savings_usd=savings,
                rationale=(
                    f"Safe surplus above donor floor ({donor_min_req} units); "
                    f"{round(float(c['usable_days']), 1)}d usable shelf life after {c['transit_days']}d transit + 1d inspection."
                ),
            )
        )

    # Persisted orders
    order_query = """
        SELECT o.*, sf.name AS source_facility_name, tf.name AS target_facility_name,
               m.name AS medicine_name, b.lot_number, b.expiry_date
        FROM redistribution_orders o
        JOIN facilities sf ON sf.id = o.source_facility_id
        JOIN facilities tf ON tf.id = o.target_facility_id
        JOIN medicines m ON m.id = o.medicine_id
        JOIN inventory_batches b ON b.id = o.source_batch_id
    """
    params: list[str] = []
    if facility_id:
        order_query += " WHERE o.source_facility_id = ? OR o.target_facility_id = ?"
        params.extend([facility_id, facility_id])
    order_query += " ORDER BY o.created_at DESC"

    order_rows = conn.execute(order_query, params).fetchall()
    orders = [
        RedistributionOrderOut(
            id=r["id"],
            source_facility_id=r["source_facility_id"],
            source_facility_name=r["source_facility_name"],
            target_facility_id=r["target_facility_id"],
            target_facility_name=r["target_facility_name"],
            medicine_id=r["medicine_id"],
            medicine_name=r["medicine_name"],
            source_batch_id=r["source_batch_id"],
            destination_batch_id=r["destination_batch_id"],
            lot_number=r["lot_number"],
            expiry_date=r["expiry_date"],
            quantity=int(r["quantity"]),
            distance_km=float(r["distance_km"]),
            estimated_transit_days=float(r["estimated_transit_days"]),
            estimated_savings_usd=float(r["estimated_savings_usd"]),
            is_manual_override=bool(r["is_manual_override"]),
            donor_min_protected_qty=r["donor_min_protected_qty"],
            override_reason=r["override_reason"],
            excess_evidence_note=r["excess_evidence_note"],
            proposed_by=r["proposed_by"],
            approved_by=r["approved_by"],
            status=r["status"],
            physical_location=r["physical_location"],
            inspection_passed=bool(r["inspection_passed"]) if r["inspection_passed"] is not None else None,
            inspection_note=r["inspection_note"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )
        for r in order_rows
    ]

    return RedistributionListResponse(auto_proposals=proposals, orders=orders)
