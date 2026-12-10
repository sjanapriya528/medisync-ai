"""Tests for atomic reservations, batch lineage, and transfer state transitions."""

import sqlite3
from fastapi import HTTPException
import pytest

from app.models.analytics import TransferStatusTransitionRequest
from app.services.ledger import create_auto_proposal_order, transition_transfer_status


def test_reservation_lifecycle_and_lineage(db_conn: sqlite3.Connection) -> None:
    order = create_auto_proposal_order(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 50, actor="ops-coordinator"
    )
    assert order.status == "proposed"

    # Approve -> reserves 50 units on BAT-1004
    approved = transition_transfer_status(
        db_conn, order.id, TransferStatusTransitionRequest(target_status="approved"), actor="ops-coordinator"
    )
    assert approved.status == "approved"
    b = db_conn.execute("SELECT quantity_on_hand, reserved_quantity FROM inventory_batches WHERE id = 'BAT-1004'").fetchone()
    assert b["reserved_quantity"] == 50

    # Dispatch -> in_transit; cannot cancel or reject anymore
    in_transit = transition_transfer_status(
        db_conn,
        order.id,
        TransferStatusTransitionRequest(
            target_status="in_transit",
            physical_location_note="Truck #9",
            responsible_custodian="Carrier #9",
        ),
        actor="ops-coordinator",
    )
    assert in_transit.status == "in_transit"
    b2 = db_conn.execute("SELECT quantity_on_hand, reserved_quantity FROM inventory_batches WHERE id = 'BAT-1004'").fetchone()
    assert b2["quantity_on_hand"] == 830
    assert b2["reserved_quantity"] == 0

    with pytest.raises(HTTPException) as exc:
        transition_transfer_status(
            db_conn,
            order.id,
            TransferStatusTransitionRequest(target_status="cancelled", reason="Too late"),
            actor="ops-coordinator",
        )
    assert exc.value.status_code == 409

    with pytest.raises(HTTPException) as exc_rej:
        transition_transfer_status(
            db_conn,
            order.id,
            TransferStatusTransitionRequest(target_status="rejected", reason="Too late"),
            actor="ops-coordinator",
        )
    assert exc_rej.value.status_code == 409

    # Complete -> destination batch created at FAC-001 preserving lot, expiry, and origin_batch_id
    completed = transition_transfer_status(
        db_conn,
        order.id,
        TransferStatusTransitionRequest(target_status="completed"),
        actor="ops-coordinator",
    )
    assert completed.status == "completed"
    assert completed.destination_batch_id is not None
    dest = db_conn.execute("SELECT * FROM inventory_batches WHERE id = ?", (completed.destination_batch_id,)).fetchone()
    assert dest["facility_id"] == "FAC-001"
    assert dest["quantity_on_hand"] == 50
    assert dest["lot_number"] == completed.lot_number
    assert dest["expiry_date"] == completed.expiry_date
    assert dest["origin_batch_id"] == "BAT-1004"


def test_approved_cancellation_releases_reservation(db_conn: sqlite3.Connection) -> None:
    order = create_auto_proposal_order(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 40, actor="ops-coordinator"
    )
    transition_transfer_status(
        db_conn, order.id, TransferStatusTransitionRequest(target_status="approved"), actor="ops-coordinator"
    )
    cancelled = transition_transfer_status(
        db_conn,
        order.id,
        TransferStatusTransitionRequest(target_status="cancelled", reason="Route rescheduled"),
        actor="ops-coordinator",
    )
    assert cancelled.status == "cancelled"
    b = db_conn.execute("SELECT reserved_quantity FROM inventory_batches WHERE id = 'BAT-1004'").fetchone()
    assert b["reserved_quantity"] == 0


def test_concurrent_over_allocation_blocked_on_approval(db_conn: sqlite3.Connection) -> None:
    # Two proposed orders each requesting 600 units from BAT-1004 (880 available)
    o1 = create_auto_proposal_order(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 600, actor="ops-coordinator"
    )
    o2 = create_auto_proposal_order(
        db_conn, "FAC-003", "FAC-002", "MED-001", "BAT-1004", 600, actor="ops-coordinator"
    )
    transition_transfer_status(
        db_conn, o1.id, TransferStatusTransitionRequest(target_status="approved"), actor="ops-coordinator"
    )
    with pytest.raises(HTTPException) as exc:
        transition_transfer_status(
            db_conn, o2.id, TransferStatusTransitionRequest(target_status="approved"), actor="ops-coordinator"
        )
    assert exc.value.status_code == 409
