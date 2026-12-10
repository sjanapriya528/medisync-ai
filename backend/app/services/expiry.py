"""Medicine Expiry Intelligence using FEFO simulation."""

from datetime import date
import sqlite3

from app.models.analytics import ExpiryBatchRisk, ExpirySummaryResponse, StockoutForecastItem
from app.services.forecasting import compute_stockout_forecasts


def compute_expiry_intelligence(
    conn: sqlite3.Connection,
    facility_id: str | None = None,
    medicine_id: str | None = None,
    as_of_date: date | None = None,
    forecasts: list[StockoutForecastItem] | None = None,
) -> ExpirySummaryResponse:
    """Simulate FEFO consumption across batches to quantify expiry waste risk."""
    today = as_of_date or date.today()
    if forecasts is None:
        forecasts = compute_stockout_forecasts(conn, facility_id=facility_id, medicine_id=medicine_id, as_of_date=today)

    forecast_map: dict[tuple[str, str], StockoutForecastItem] = {
        (f.facility_id, f.medicine_id): f for f in forecasts
    }

    query = """
        SELECT b.id AS batch_id, b.facility_id, f.name AS facility_name,
               b.medicine_id, m.name AS medicine_name, m.unit_cost_usd,
               b.lot_number, b.quantity_on_hand, b.reserved_quantity, b.expiry_date
        FROM inventory_batches b
        JOIN facilities f ON f.id = b.facility_id
        JOIN medicines m ON m.id = b.medicine_id
        WHERE b.quantity_on_hand > 0
    """
    params: list[str] = []
    if facility_id:
        query += " AND b.facility_id = ?"
        params.append(facility_id)
    if medicine_id:
        query += " AND b.medicine_id = ?"
        params.append(medicine_id)
    query += " ORDER BY b.facility_id, b.medicine_id, b.expiry_date ASC"

    rows = conn.execute(query, params).fetchall()

    # Group batches by (facility_id, medicine_id) in FEFO order
    grouped: dict[tuple[str, str], list[sqlite3.Row]] = {}
    for r in rows:
        grouped.setdefault((r["facility_id"], r["medicine_id"]), []).append(r)

    items: list[ExpiryBatchRisk] = []
    bucket_totals = {"expired": 0, "0-30d": 0, "31-60d": 0, "61-90d": 0, ">90d": 0}
    total_waste_units = 0
    total_value_at_risk = 0.0

    for (f_id, m_id), batch_list in grouped.items():
        fc = forecast_map.get((f_id, m_id))
        d_hat = fc.predicted_daily_demand if fc else None
        data_status = fc.data_status if fc else "no_data"

        # Cumulative days of FEFO consumption elapsed before reaching the next batch
        cumulative_days_consumed = 0.0

        for b in batch_list:
            exp_date = date.fromisoformat(b["expiry_date"])
            days_to_exp = (exp_date - today).days
            on_hand = int(b["quantity_on_hand"])
            reserved = int(b["reserved_quantity"])
            available = on_hand - reserved
            unit_cost = float(b["unit_cost_usd"])

            if days_to_exp <= 0:
                bucket = "expired"
                waste_units = on_hand
                manual_review = data_status == "no_data"
            else:
                if days_to_exp <= 30:
                    bucket = "0-30d"
                elif days_to_exp <= 60:
                    bucket = "31-60d"
                elif days_to_exp <= 90:
                    bucket = "61-90d"
                else:
                    bucket = ">90d"

                if d_hat is None:
                    # no_data: flag near-expiry stock for manual review rather than guessing waste
                    waste_units = 0
                    manual_review = days_to_exp <= 60
                elif d_hat == 0:
                    waste_units = available
                    manual_review = False
                else:
                    # Available days left to consume this batch after prior FEFO batches
                    remaining_window = max(0.0, float(days_to_exp) - cumulative_days_consumed)
                    consumable = int(remaining_window * d_hat)
                    used_from_batch = min(available, consumable)
                    waste_units = max(0, available - used_from_batch)
                    cumulative_days_consumed += used_from_batch / d_hat
                    manual_review = False

            bucket_totals[bucket] += available if bucket != "expired" else on_hand
            val_risk = round(waste_units * unit_cost, 2)
            total_waste_units += waste_units
            total_value_at_risk += val_risk

            items.append(
                ExpiryBatchRisk(
                    batch_id=b["batch_id"],
                    facility_id=f_id,
                    facility_name=b["facility_name"],
                    medicine_id=m_id,
                    medicine_name=b["medicine_name"],
                    lot_number=b["lot_number"],
                    expiry_date=b["expiry_date"],
                    days_to_expiry=days_to_exp,
                    expiry_bucket=bucket,  # type: ignore[arg-type]
                    quantity_on_hand=on_hand,
                    reserved_quantity=reserved,
                    available_quantity=available,
                    projected_waste_units=waste_units,
                    value_at_risk_usd=val_risk,
                    manual_review_required=manual_review,
                    data_status=data_status,
                )
            )

    items.sort(key=lambda x: x.days_to_expiry)
    return ExpirySummaryResponse(
        total_value_at_risk_usd=round(total_value_at_risk, 2),
        total_projected_waste_units=total_waste_units,
        bucket_totals=bucket_totals,
        items=items,
    )
