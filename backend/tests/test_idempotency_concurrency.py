"""Tests for scoped idempotency keys, manual proposal dedup, and concurrency."""

import sqlite3
from fastapi import HTTPException
import pytest

from app.models.analytics import ManualRedistributionRequest, TransferStatusTransitionRequest
from app.services.ledger import create_auto_proposal_order, create_manual_proposal, transition_transfer_status


def test_scoped_idempotency_replay_and_hash_mismatch(db_conn: sqlite3.Connection) -> None:
    order = create_auto_proposal_order(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 20, actor="ops-coordinator"
    )
    req = TransferStatusTransitionRequest(target_status="approved")

    # First call reserves 20
    res1 = transition_transfer_status(
        db_conn, order.id, req, actor="ops-coordinator", idempotency_key="key-1", endpoint="/status"
    )
    # Replay with same key, endpoint, actor, and payload -> returns cached without double-reserving
    res2 = transition_transfer_status(
        db_conn, order.id, req, actor="ops-coordinator", idempotency_key="key-1", endpoint="/status"
    )
    assert res1.id == res2.id
    b = db_conn.execute("SELECT reserved_quantity FROM inventory_batches WHERE id = 'BAT-1004'").fetchone()
    assert b["reserved_quantity"] == 20

    # Same key + endpoint + actor with DIFFERENT payload -> 409 Conflict
    with pytest.raises(HTTPException) as exc:
        transition_transfer_status(
            db_conn,
            order.id,
            TransferStatusTransitionRequest(target_status="cancelled", reason="Diff payload"),
            actor="ops-coordinator",
            idempotency_key="key-1",
            endpoint="/status",
        )
    assert exc.value.status_code == 409

    # Same key + DIFFERENT actor ("ops-auditor") or DIFFERENT endpoint does NOT collide
    order2 = create_auto_proposal_order(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 15, actor="ops-auditor"
    )
    res_other_actor = transition_transfer_status(
        db_conn, order2.id, req, actor="ops-auditor", idempotency_key="key-1", endpoint="/status"
    )
    assert res_other_actor.status == "approved"
    res_other_ep = transition_transfer_status(
        db_conn,
        order.id,
        TransferStatusTransitionRequest(target_status="cancelled", reason="Cancelled by coordinator"),
        actor="ops-coordinator",
        idempotency_key="key-1",
        endpoint="/status-other",
    )
    assert res_other_ep.status == "cancelled"


def test_manual_proposal_dedup_and_active_status_rejection(db_conn: sqlite3.Connection) -> None:
    req = ManualRedistributionRequest(
        source_facility_id="FAC-004",
        target_facility_id="FAC-001",
        medicine_id="MED-001",
        source_batch_id="BAT-1005",
        quantity=30,
        donor_min_protected_qty=50,
        override_reason="Verified physical shelf surplus at Harborview",
        excess_evidence_note="Physical count sheet #HC-2026-09 signed by pharmacist",
    )
    # No Idempotency-Key provided
    r1 = create_manual_proposal(db_conn, req, actor="ops-coordinator", idempotency_key=None)
    assert r1["deduplicated"] is False
    order_id = r1["order"]["id"]

    # Retry identical request without Idempotency-Key -> deduplicated, no second row
    r2 = create_manual_proposal(db_conn, req, actor="ops-coordinator", idempotency_key=None)
    assert r2["deduplicated"] is True
    assert r2["order"]["id"] == order_id

    # Transition to approved -> in_transit -> failed_delivery
    transition_transfer_status(db_conn, order_id, TransferStatusTransitionRequest(target_status="approved"), "ops-coordinator")
    transition_transfer_status(
        db_conn, order_id,
        TransferStatusTransitionRequest(target_status="in_transit", physical_location_note="Truck 4", responsible_custodian="Carrier 4"),
        "ops-coordinator",
    )
    transition_transfer_status(
        db_conn, order_id,
        TransferStatusTransitionRequest(target_status="failed_delivery", reason="Clinic closed", physical_location_note="Hub 4", responsible_custodian="Carrier 4"),
        "ops-coordinator",
    )

    # Duplicate manual proposal must be REJECTED (409) while existing transfer is in failed_delivery
    with pytest.raises(HTTPException) as exc_fd:
        create_manual_proposal(db_conn, req, actor="ops-coordinator", idempotency_key=None)
    assert exc_fd.value.status_code == 409

    # Transition to return_in_transit -> duplicate manual proposal must STILL be REJECTED (409)
    transition_transfer_status(
        db_conn, order_id,
        TransferStatusTransitionRequest(target_status="return_in_transit", physical_location_note="Return Van", responsible_custodian="Carrier 4"),
        "ops-coordinator",
    )
    with pytest.raises(HTTPException) as exc_rit:
        create_manual_proposal(db_conn, req, actor="ops-coordinator", idempotency_key=None)
    assert exc_rit.value.status_code == 409

    # Direct DB insert must also be rejected by idx_unique_active_manual_proposal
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
                'ORD-DUP-DB', 'FAC-004', 'FAC-001', 'MED-001',
                'BAT-1005', NULL, 20, 15.0, 0.54, 170.0, 1,
                50, 'override', 'evidence', 'ops-coordinator', NULL, 'proposed', 'donor_facility',
                NULL, NULL, ?, ?
            )
            """,
            (now, now),
        )
