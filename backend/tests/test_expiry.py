"""Tests for FEFO Medicine Expiry Intelligence."""

from datetime import date, timedelta
import sqlite3

from app.database import get_connection, init_schema
from app.services.expiry import compute_expiry_intelligence


def test_fefo_multi_lot_and_no_data_flag() -> None:
    conn = get_connection(":memory:")
    init_schema(conn)
    today = date.today()
    conn.execute("INSERT INTO facilities VALUES ('F1', 'Fac 1', 'hospital', 'R1', 37.7, -122.4, 1, 3)")
    conn.execute("INSERT INTO facilities VALUES ('F2', 'Fac 2', 'clinic', 'R1', 37.8, -122.3, 1, 3)")
    conn.execute("INSERT INTO medicines VALUES ('M1', 'Med 1', 'Gen', 'Cat', 'vial', 'V', 0, 10.0, 180)")

    # F1 consumes 10/day: lot B1 (20d, 100 units) is consumed in 10d; lot B2 (25d, 200 units) has 15d left -> 150 usable, 50 waste
    conn.execute("INSERT INTO inventory_batches VALUES ('B1', 'F1', 'M1', 'L1', 100, 0, ?, ?, NULL, ?)",
                 (today.isoformat(), (today + timedelta(days=20)).isoformat(), today.isoformat()))
    conn.execute("INSERT INTO inventory_batches VALUES ('B2', 'F1', 'M1', 'L2', 200, 0, ?, ?, NULL, ?)",
                 (today.isoformat(), (today + timedelta(days=25)).isoformat(), today.isoformat()))
    for i in range(60):
        conn.execute("INSERT INTO consumption_history (facility_id, medicine_id, consumption_date, units_consumed) VALUES ('F1', 'M1', ?, 10)",
                     ((today - timedelta(days=i)).isoformat(),))

    # F2 has no_data and near-expiry lot -> manual_review_required = True
    conn.execute("INSERT INTO inventory_batches VALUES ('B3', 'F2', 'M1', 'L3', 50, 0, ?, ?, NULL, ?)",
                 (today.isoformat(), (today + timedelta(days=15)).isoformat(), today.isoformat()))

    exp = compute_expiry_intelligence(conn, as_of_date=today)
    by_id = {x.batch_id: x for x in exp.items}
    assert by_id["B1"].projected_waste_units == 0
    assert by_id["B2"].projected_waste_units == 50
    assert by_id["B2"].value_at_risk_usd == 500.0
    assert by_id["B3"].manual_review_required is True
    assert by_id["B3"].data_status == "no_data"
