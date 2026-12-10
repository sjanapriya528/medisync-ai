"""Facilities router."""

from datetime import date
from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.database import get_connection
from app.models.common import FacilitySummary
from app.services.forecasting import compute_stockout_forecasts

router = APIRouter(prefix="/facilities", tags=["facilities"])


@router.get("", response_model=list[FacilitySummary])
def list_facilities(settings: Settings = Depends(get_settings)) -> list[FacilitySummary]:
    """List all healthcare facilities with aggregated inventory & risk KPIs."""
    conn = get_connection(settings.db_path)
    today = date.today()
    today_str = today.isoformat()
    try:
        facs = conn.execute("SELECT * FROM facilities ORDER BY id ASC").fetchall()
        forecasts = compute_stockout_forecasts(conn, as_of_date=today)

        crit_map: dict[str, int] = {}
        sku_map: dict[str, int] = {}
        for fc in forecasts:
            sku_map[fc.facility_id] = sku_map.get(fc.facility_id, 0) + 1
            if fc.risk_level == "CRITICAL":
                crit_map[fc.facility_id] = crit_map.get(fc.facility_id, 0) + 1

        batch_agg = conn.execute(
            """
            SELECT facility_id,
                   COALESCE(SUM(CASE WHEN expiry_date > ? THEN quantity_on_hand - reserved_quantity ELSE 0 END), 0) AS usable,
                   COALESCE(SUM(CASE WHEN expiry_date > ? AND julianday(expiry_date) - julianday(?) <= 30 THEN quantity_on_hand - reserved_quantity ELSE 0 END), 0) AS exp30
            FROM inventory_batches
            GROUP BY facility_id
            """,
            (today_str, today_str, today_str),
        ).fetchall()
        b_map = {r["facility_id"]: (int(r["usable"]), int(r["exp30"])) for r in batch_agg}

        quar_agg = conn.execute(
            """
            SELECT facility_id, COALESCE(SUM(quantity), 0) AS q_qty
            FROM quarantined_inventory
            WHERE status = 'quarantined'
            GROUP BY facility_id
            """
        ).fetchall()
        q_map = {r["facility_id"]: int(r["q_qty"]) for r in quar_agg}

        return [
            FacilitySummary(
                id=f["id"],
                name=f["name"],
                facility_type=f["facility_type"],
                region=f["region"],
                latitude=float(f["latitude"]),
                longitude=float(f["longitude"]),
                has_cold_chain=bool(f["has_cold_chain"]),
                lead_time_days=int(f["lead_time_days"]),
                total_skus=sku_map.get(f["id"], 0),
                usable_units=b_map.get(f["id"], (0, 0))[0],
                critical_stockouts=crit_map.get(f["id"], 0),
                expiring_30d_units=b_map.get(f["id"], (0, 0))[1],
                quarantined_units=q_map.get(f["id"], 0),
            )
            for f in facs
        ]
    finally:
        conn.close()
