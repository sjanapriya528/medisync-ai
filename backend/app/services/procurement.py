"""Intelligent Procurement Planning without double-counting."""

from datetime import date
import math
import sqlite3

from app.config import Settings, get_settings
from app.models.analytics import (
    ProcurementListResponse,
    ProcurementOrderOut,
    ProcurementRecommendation,
)
from app.services.expiry import compute_expiry_intelligence
from app.services.forecasting import compute_stockout_forecasts


def compute_procurement_view(
    conn: sqlite3.Connection,
    facility_id: str | None = None,
    as_of_date: date | None = None,
    settings: Settings | None = None,
) -> ProcurementListResponse:
    """Compute double-count-free NetPosition and procurement recommendations."""
    cfg = settings or get_settings()
    today = as_of_date or date.today()

    forecasts = compute_stockout_forecasts(conn, facility_id=facility_id, as_of_date=today)
    expiry_summary = compute_expiry_intelligence(
        conn, facility_id=facility_id, as_of_date=today, forecasts=forecasts
    )

    waste_map: dict[tuple[str, str], int] = {}
    for item in expiry_summary.items:
        key = (item.facility_id, item.medicine_id)
        waste_map[key] = waste_map.get(key, 0) + item.projected_waste_units

    med_cost_map: dict[str, float] = {
        r["id"]: float(r["unit_cost_usd"])
        for r in conn.execute("SELECT id, unit_cost_usd FROM medicines").fetchall()
    }

    # Committed inbound transfers: approved or in_transit ONLY (stops on failed_delivery)
    inbound_rows = conn.execute(
        """
        SELECT target_facility_id, medicine_id, COALESCE(SUM(quantity), 0) AS qty
        FROM redistribution_orders
        WHERE status IN ('approved', 'in_transit')
        GROUP BY target_facility_id, medicine_id
        """
    ).fetchall()
    inbound_map = {(r["target_facility_id"], r["medicine_id"]): int(r["qty"]) for r in inbound_rows}

    # Open POs: approved or ordered ONLY (excludes draft, received, cancelled)
    po_rows = conn.execute(
        """
        SELECT facility_id, medicine_id, COALESCE(SUM(recommended_qty), 0) AS qty
        FROM procurement_orders
        WHERE status IN ('approved', 'ordered')
        GROUP BY facility_id, medicine_id
        """
    ).fetchall()
    open_po_map = {(r["facility_id"], r["medicine_id"]): int(r["qty"]) for r in po_rows}

    recommendations: list[ProcurementRecommendation] = []
    for fc in forecasts:
        key = (fc.facility_id, fc.medicine_id)
        usable = fc.usable_stock
        reserved = fc.reserved_stock
        inbound = inbound_map.get(key, 0)
        open_po = open_po_map.get(key, 0)
        waste = waste_map.get(key, 0)

        net_pos = usable + inbound + open_po - waste
        unit_cost = med_cost_map.get(fc.medicine_id, 0.0)

        if fc.data_status == "no_data":
            recommendations.append(
                ProcurementRecommendation(
                    facility_id=fc.facility_id,
                    facility_name=fc.facility_name,
                    medicine_id=fc.medicine_id,
                    medicine_name=fc.medicine_name,
                    criticality=fc.criticality,
                    usable_on_hand=usable,
                    reserved_on_hand=reserved,
                    committed_inbound_transfers=inbound,
                    open_po_qty=open_po,
                    projected_expiry_waste=waste,
                    net_position=net_pos,
                    reorder_point=None,
                    recommended_qty=0,
                    estimated_cost_usd=0.0,
                    urgency="normal",
                    manual_review_required=True,
                    data_status=fc.data_status,
                )
            )
            continue

        rop = int(fc.reorder_point or 0)
        d_hat = float(fc.predicted_daily_demand or 0.0)
        ss = int(fc.safety_stock or 0)

        if d_hat > 0 and net_pos <= rop:
            target_level = int(math.ceil(d_hat * (fc.lead_time_days + cfg.procurement_review_period_days) + ss))
            rec_qty = max(0, target_level - net_pos)
            urgency = "critical" if net_pos <= ss else ("high" if net_pos <= int(rop * 0.85) else "normal")
        else:
            rec_qty = 0
            urgency = "normal"

        if rec_qty > 0 or net_pos <= rop:
            recommendations.append(
                ProcurementRecommendation(
                    facility_id=fc.facility_id,
                    facility_name=fc.facility_name,
                    medicine_id=fc.medicine_id,
                    medicine_name=fc.medicine_name,
                    criticality=fc.criticality,
                    usable_on_hand=usable,
                    reserved_on_hand=reserved,
                    committed_inbound_transfers=inbound,
                    open_po_qty=open_po,
                    projected_expiry_waste=waste,
                    net_position=net_pos,
                    reorder_point=rop,
                    recommended_qty=rec_qty,
                    estimated_cost_usd=round(rec_qty * unit_cost, 2),
                    urgency=urgency,  # type: ignore[arg-type]
                    manual_review_required=False,
                    data_status=fc.data_status,
                )
            )

    urgency_rank = {"critical": 0, "high": 1, "normal": 2}
    recommendations.sort(key=lambda r: (urgency_rank.get(r.urgency, 9), -r.recommended_qty))

    po_query = """
        SELECT p.*, f.name AS facility_name, m.name AS medicine_name
        FROM procurement_orders p
        JOIN facilities f ON f.id = p.facility_id
        JOIN medicines m ON m.id = p.medicine_id
    """
    params: list[str] = []
    if facility_id:
        po_query += " WHERE p.facility_id = ?"
        params.append(facility_id)
    po_query += " ORDER BY p.created_at DESC"

    orders = [
        ProcurementOrderOut(
            id=r["id"],
            facility_id=r["facility_id"],
            facility_name=r["facility_name"],
            medicine_id=r["medicine_id"],
            medicine_name=r["medicine_name"],
            recommended_qty=int(r["recommended_qty"]),
            estimated_cost_usd=float(r["estimated_cost_usd"]),
            urgency=r["urgency"],
            status=r["status"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )
        for r in conn.execute(po_query, params).fetchall()
    ]

    return ProcurementListResponse(recommendations=recommendations, orders=orders)
