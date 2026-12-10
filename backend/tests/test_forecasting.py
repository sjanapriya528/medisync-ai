"""Tests for missing-data-aware forecasting and confidence matrix."""

from datetime import date, timedelta
import sqlite3

from app.database import get_connection, init_schema
from app.services.forecasting import compute_stockout_forecasts


def _setup_minimal_db() -> sqlite3.Connection:
    conn = get_connection(":memory:")
    init_schema(conn)
    conn.execute(
        "INSERT INTO facilities VALUES ('F1', 'Test Fac', 'hospital', 'R1', 37.7, -122.4, 1, 4)"
    )
    conn.execute(
        "INSERT INTO medicines VALUES ('M1', 'Med One', 'Gen', 'Cat', 'vial', 'V', 0, 10.0, 365)"
    )
    today = date.today()
    conn.execute(
        "INSERT INTO inventory_batches VALUES ('B1', 'F1', 'M1', 'LOT1', 100, 0, ?, ?, NULL, ?)",
        ((today - timedelta(days=10)).isoformat(), (today + timedelta(days=90)).isoformat(), today.isoformat()),
    )
    return conn


def test_no_data_branch() -> None:
    conn = _setup_minimal_db()
    items = compute_stockout_forecasts(conn)
    assert len(items) == 1
    fc = items[0]
    assert fc.data_status == "no_data"
    assert fc.forecast_confidence == "none"
    assert fc.forecast_method == "static_safety_policy"
    assert fc.predicted_daily_demand is None
    assert fc.doi_days is None
    assert fc.missing_days == 60


def test_sparse_insufficient_data_precedence() -> None:
    conn = _setup_minimal_db()
    today = date.today()
    # Only 8 observed zero days (<14): sparse_data must take precedence over actual_zero_demand
    for i in range(8):
        dt = (today - timedelta(days=i)).isoformat()
        conn.execute("INSERT INTO consumption_history (facility_id, medicine_id, consumption_date, units_consumed) VALUES ('F1', 'M1', ?, 0)", (dt,))
    fc = compute_stockout_forecasts(conn, as_of_date=today)[0]
    assert fc.data_status == "insufficient_data"
    assert fc.forecast_confidence == "low"
    assert fc.forecast_method == "conservative_observed_fallback"


def test_actual_zero_demand_before_cv() -> None:
    conn = _setup_minimal_db()
    today = date.today()
    for i in range(55):
        dt = (today - timedelta(days=i)).isoformat()
        conn.execute("INSERT INTO consumption_history (facility_id, medicine_id, consumption_date, units_consumed) VALUES ('F1', 'M1', ?, 0)", (dt,))
    fc = compute_stockout_forecasts(conn, as_of_date=today)[0]
    assert fc.data_status == "sufficient"
    assert fc.demand_regime == "actual_zero_demand"
    assert fc.predicted_daily_demand == 0.0
    assert fc.doi_days is None
    assert fc.forecast_confidence == "high"


def test_missing_dates_not_filled_as_zero() -> None:
    conn = _setup_minimal_db()
    today = date.today()
    # 36 observed days of 20 units/day, 24 missing days -> mean must stay ~20, NOT 12!
    for i in range(36):
        dt = (today - timedelta(days=i)).isoformat()
        conn.execute("INSERT INTO consumption_history (facility_id, medicine_id, consumption_date, units_consumed) VALUES ('F1', 'M1', ?, 20)", (dt,))
    fc = compute_stockout_forecasts(conn, as_of_date=today)[0]
    assert fc.observed_days == 36
    assert fc.missing_days == 24
    assert fc.predicted_daily_demand == 20.0
    assert fc.forecast_confidence == "medium"


def test_unmitigated_spikes_and_conflicting_demand_never_high() -> None:
    conn = _setup_minimal_db()
    today = date.today()
    for i in range(60):
        dt = (today - timedelta(days=i)).isoformat()
        val = 100 if i in (2, 5) else 10
        conn.execute("INSERT INTO consumption_history (facility_id, medicine_id, consumption_date, units_consumed) VALUES ('F1', 'M1', ?, ?)", (dt, val))
    fc = compute_stockout_forecasts(conn, as_of_date=today)[0]
    assert fc.spike_detected is True
    assert fc.forecast_confidence == "low"

    # Conflicting regime shift (first 30d = 5, last 30d = 25)
    conn.execute("DELETE FROM consumption_history")
    for i in range(60):
        dt = (today - timedelta(days=i)).isoformat()
        val = 25 if i < 30 else 5
        conn.execute("INSERT INTO consumption_history (facility_id, medicine_id, consumption_date, units_consumed) VALUES ('F1', 'M1', ?, ?)", (dt, val))
    fc2 = compute_stockout_forecasts(conn, as_of_date=today)[0]
    assert fc2.forecast_confidence == "low"
    assert fc2.demand_regime == "erratic_conflicting"

    # High CV (> 1.0) without regime shift also -> low confidence
    conn.execute("DELETE FROM consumption_history")
    for i in range(60):
        dt = (today - timedelta(days=i)).isoformat()
        val = 40 if i % 4 == 0 else 1
        conn.execute("INSERT INTO consumption_history (facility_id, medicine_id, consumption_date, units_consumed) VALUES ('F1', 'M1', ?, ?)", (dt, val))
    fc_cv = compute_stockout_forecasts(conn, as_of_date=today)[0]
    assert fc_cv.forecast_confidence == "low"
    assert fc_cv.demand_regime == "erratic_conflicting"


def test_stable_high_confidence_and_risk_tiers() -> None:
    conn = _setup_minimal_db()
    today = date.today()
    # 60 days steady ~10/day -> 100 units usable = 10d DOI, L=4 -> HIGH risk, high confidence
    for i in range(60):
        dt = (today - timedelta(days=i)).isoformat()
        val = 10 if i % 2 == 0 else 11
        conn.execute("INSERT INTO consumption_history (facility_id, medicine_id, consumption_date, units_consumed) VALUES ('F1', 'M1', ?, ?)", (dt, val))
    fc = compute_stockout_forecasts(conn, as_of_date=today)[0]
    assert fc.forecast_confidence == "high"
    assert fc.demand_regime == "stable"
    assert fc.safety_stock is not None and fc.reorder_point is not None
    assert fc.risk_level == "HIGH"

