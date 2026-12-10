"""Tests for off-site custody tracking and append-only custody_events triggers."""

import sqlite3
import pytest

from app.models.analytics import TransferStatusTransitionRequest
from app.services.ledger import create_auto_proposal_order, transition_transfer_status


def test_custody_chain_and_offsite_isolation(db_conn: sqlite3.Connection) -> None:
    order = create_auto_proposal_order(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 25, actor="ops-coordinator"
    )
    transition_transfer_status(db_conn, order.id, TransferStatusTransitionRequest(target_status="approved"), "ops-coordinator")
    transition_transfer_status(
        db_conn, order.id,
        TransferStatusTransitionRequest(target_status="in_transit", physical_location_note="Route 80 Truck #5", responsible_custodian="Driver A"),
        "ops-coordinator",
    )

    # Off-site: donor deducted (880 -> 855), recipient not yet credited (still 72)
    src = db_conn.execute("SELECT quantity_on_hand FROM inventory_batches WHERE id = 'BAT-1004'").fetchone()["quantity_on_hand"]
    dst = db_conn.execute("SELECT COALESCE(SUM(quantity_on_hand), 0) AS q FROM inventory_batches WHERE facility_id = 'FAC-001' AND medicine_id = 'MED-001'").fetchone()["q"]
    assert src == 855
    assert dst == 72

    transition_transfer_status(
        db_conn, order.id,
        TransferStatusTransitionRequest(target_status="failed_delivery", reason="Road closure", physical_location_note="Hub West", responsible_custodian="Hub West Lead"),
        "ops-coordinator",
    )
    transition_transfer_status(
        db_conn, order.id,
        TransferStatusTransitionRequest(target_status="return_in_transit", physical_location_note="Return Van #2", responsible_custodian="Driver B"),
        "ops-coordinator",
    )
    transition_transfer_status(
        db_conn, order.id,
        TransferStatusTransitionRequest(target_status="returned_to_origin", inspection_passed=True, inspection_note="Seal intact"),
        "ops-coordinator",
    )

    # Restocked back to donor after physical inspection
    src_after = db_conn.execute("SELECT quantity_on_hand FROM inventory_batches WHERE id = 'BAT-1004'").fetchone()["quantity_on_hand"]
    assert src_after == 880

    events = db_conn.execute("SELECT custody_state FROM custody_events WHERE transfer_id = ? ORDER BY rowid ASC", (order.id,)).fetchall()
    assert [e["custody_state"] for e in events] == [
        "in_transit_outbound",
        "carrier_hold_failed_delivery",
        "in_transit_return",
        "donor_returned_inspected",
    ]

    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute("UPDATE custody_events SET physical_location = 'tamper' WHERE transfer_id = ?", (order.id,))
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute("DELETE FROM custody_events WHERE transfer_id = ?", (order.id,))
