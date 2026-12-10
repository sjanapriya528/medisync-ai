"""Tests for safe redistribution constraints, aggregate donor floor, and manual overrides."""

from datetime import date, timedelta
import sqlite3

import pytest

from app.services.redistribution import generate_redistribution_view, validate_transfer_constraints


def test_no_data_donor_blocked_from_auto_redistribution(db_conn: sqlite3.Connection) -> None:
    view = generate_redistribution_view(db_conn)
    # FAC-004 + MED-001 has no_data and near-expiry BAT-1005; must NEVER appear in auto_proposals
    assert all(p.source_facility_id != "FAC-004" for p in view.auto_proposals)
    ok, reason, _, _ = validate_transfer_constraints(
        db_conn, "FAC-004", "FAC-001", "MED-001", "BAT-1005", 20, is_manual_override=False
    )
    assert ok is False
    assert "no consumption history" in reason.lower()


def test_cold_chain_and_donor_safety_floor(db_conn: sqlite3.Connection) -> None:
    # FAC-004 lacks cold chain -> cannot receive MED-002 (Insulin)
    ok, reason, _, _ = validate_transfer_constraints(
        db_conn, "FAC-003", "FAC-004", "MED-002", "BAT-2004", 10, is_manual_override=False
    )
    assert ok is False
    assert "cold-chain" in reason.lower()

    # Donor aggregate floor across BAT-1003 (280) + BAT-1004 (880) = 1160; requesting 880 with manual floor 300 leaves 280 < 300 -> fail
    ok3, reason3, _, _ = validate_transfer_constraints(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 880,
        is_manual_override=True, donor_min_protected_qty=300
    )
    assert ok3 is False
    assert "protected floor" in reason3.lower()

    # Multi-batch aggregate check: requesting 880 with manual floor 280 SUCCEEDS because BAT-1003 (280) covers the floor!
    ok4, _, _, _ = validate_transfer_constraints(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 880,
        is_manual_override=True, donor_min_protected_qty=280
    )
    assert ok4 is True

    # If BAT-1003 is expired, it must be excluded from aggregate usable -> 880 - 880 = 0 < 280 -> fail
    today = date.today()
    db_conn.execute("UPDATE inventory_batches SET expiry_date = ? WHERE id = 'BAT-1003'", ((today - timedelta(days=1)).isoformat(),))
    ok5, reason5, _, _ = validate_transfer_constraints(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 880,
        is_manual_override=True, donor_min_protected_qty=280
    )
    assert ok5 is False
    assert "protected floor" in reason5.lower()


def test_haversine_distance_limits(db_conn: sqlite3.Connection) -> None:
    # Move FAC-001 to Seattle (~1100 km -> exceeds 600 km ambient limit)
    db_conn.execute("UPDATE facilities SET latitude = 47.6062, longitude = -122.3321 WHERE id = 'FAC-001'")
    ok_amb, reason_amb, dist_amb, _ = validate_transfer_constraints(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 20, is_manual_override=False
    )
    assert ok_amb is False
    assert dist_amb > 600
    assert "exceeds maximum" in reason_amb.lower()

    # Move FAC-002 to Bakersfield (~356 km -> exceeds 350 km cold-chain limit)
    db_conn.execute("UPDATE facilities SET latitude = 35.3733, longitude = -119.0187 WHERE id = 'FAC-002'")
    ok_cc, reason_cc, dist_cc, _ = validate_transfer_constraints(
        db_conn, "FAC-003", "FAC-002", "MED-002", "BAT-2004", 10, is_manual_override=False
    )
    assert ok_cc is False
    assert dist_cc > 350
    assert "exceeds maximum" in reason_cc.lower()


def test_near_expiry_transit_and_receiving_rejection(db_conn: sqlite3.Connection) -> None:
    today = date.today()
    # Set BAT-1003 expiry to 5 days from today (< transit + 1d inspection + 7d min usable)
    db_conn.execute(
        "UPDATE inventory_batches SET expiry_date = ? WHERE id = 'BAT-1003'",
        ((today + timedelta(days=5)).isoformat(),),
    )
    ok, reason, _, _ = validate_transfer_constraints(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1003", 20, is_manual_override=False
    )
    assert ok is False
    assert "shelf life" in reason.lower()


def test_manual_override_db_check_constraints(db_conn: sqlite3.Connection) -> None:
    now = "2026-12-09T00:00:00Z"
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute(
            """
            INSERT INTO redistribution_orders (
                id, source_facility_id, target_facility_id, medicine_id,
                source_batch_id, destination_batch_id, quantity, distance_km,
                estimated_transit_days, estimated_savings_usd, is_manual_override,
                donor_min_protected_qty, override_reason, excess_evidence_note,
                proposed_by, approved_by, status, physical_location,
                inspection_passed, inspection_note, created_at, updated_at
            ) VALUES (
                'ORD-BAD-1', 'FAC-004', 'FAC-001', 'MED-001',
                'BAT-1005', NULL, 20, 15.0, 0.54, 170.0, 1,
                NULL, '', 'some note', 'ops-coordinator', NULL, 'proposed', 'donor_facility',
                NULL, NULL, ?, ?
            )
            """,
            (now, now),
        )
