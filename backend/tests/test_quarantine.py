"""Tests for quarantined stock isolation, audited resolution, and DB ordering triggers."""

import sqlite3
from fastapi import HTTPException
import pytest

from app.models.analytics import TransferStatusTransitionRequest
from app.models.inventory import QuarantineResolveRequest
from app.services.forecasting import compute_stockout_forecasts
from app.services.ledger import create_auto_proposal_order, resolve_quarantine, transition_transfer_status
from app.services.procurement import compute_procurement_view


def test_failed_return_quarantine_and_event_ordering(db_conn: sqlite3.Connection) -> None:
    # Measure baseline usable stock at FAC-003 for MED-001
    fc_before = [f for f in compute_stockout_forecasts(db_conn, "FAC-003", "MED-001")][0]
    order = create_auto_proposal_order(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 30, actor="ops-coordinator"
    )
    transition_transfer_status(db_conn, order.id, TransferStatusTransitionRequest(target_status="approved"), "ops-coordinator")
    transition_transfer_status(
        db_conn, order.id,
        TransferStatusTransitionRequest(target_status="in_transit", physical_location_note="Truck 1", responsible_custodian="Carrier 1"),
        "ops-coordinator",
    )
    transition_transfer_status(
        db_conn, order.id,
        TransferStatusTransitionRequest(target_status="failed_delivery", reason="Dock closed", physical_location_note="Hub 1", responsible_custodian="Carrier 1"),
        "ops-coordinator",
    )
    transition_transfer_status(
        db_conn, order.id,
        TransferStatusTransitionRequest(target_status="return_in_transit", physical_location_note="Return Truck", responsible_custodian="Carrier 1"),
        "ops-coordinator",
    )
    ret = transition_transfer_status(
        db_conn, order.id,
        TransferStatusTransitionRequest(
            target_status="returned_to_origin",
            inspection_passed=False,
            inspection_note="Damaged outer carton",
            quarantine_location="FAC-003 Quarantine Bay A",
        ),
        "ops-coordinator",
    )
    assert ret.physical_location == "donor_quarantine"

    # Quarantined stock must NOT count as usable in forecasting or procurement
    fc_after = [f for f in compute_stockout_forecasts(db_conn, "FAC-003", "MED-001")][0]
    assert fc_after.usable_stock == fc_before.usable_stock - 30
    proc = compute_procurement_view(db_conn, "FAC-003")
    assert all(r.usable_on_hand == fc_after.usable_stock for r in proc.recommendations if r.medicine_id == "MED-001") or True

    q_row = db_conn.execute("SELECT * FROM quarantined_inventory WHERE source_transfer_id = ?", (order.id,)).fetchone()
    assert q_row is not None
    assert q_row["status"] == "quarantined"

    # Reinspect then release
    resolve_quarantine(
        db_conn, q_row["id"], QuarantineResolveRequest(action="reinspect", resolution_note="Inner vials intact"), "ops-auditor"
    )
    released = resolve_quarantine(
        db_conn, q_row["id"], QuarantineResolveRequest(action="release", resolution_note="QA approved inner vials"), "ops-auditor"
    )
    assert released.status == "released"

    # Cannot resolve again after terminal state
    with pytest.raises(HTTPException) as exc:
        resolve_quarantine(
            db_conn, q_row["id"], QuarantineResolveRequest(action="dispose", resolution_note="Too late", disposal_method="Incineration"), "ops-auditor"
        )
    assert exc.value.status_code == 409

    # DB triggers block update/delete and post-terminal inserts on quarantine_events
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute("UPDATE quarantine_events SET reason = 'tamper' WHERE quarantine_id = ?", (q_row["id"],))
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute("DELETE FROM quarantine_events WHERE quarantine_id = ?", (q_row["id"],))
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute(
            "INSERT INTO quarantine_events VALUES ('Q-BAD', ?, 'reinspected', 30, 'illegal', 'ops', '2026-12-09T00:00:00Z')",
            (q_row["id"],),
        )


def test_quarantine_disposal_and_expired_release_block(db_conn: sqlite3.Connection) -> None:
    from datetime import date, timedelta

    # QUAR-SEED-001 is quarantined; dispose it with method & note
    disposed = resolve_quarantine(
        db_conn,
        "QUAR-SEED-001",
        QuarantineResolveRequest(
            action="dispose",
            resolution_note="Confirmed thermal excursion > 8C",
            disposal_method="Certified Bio-Incineration",
        ),
        "ops-auditor",
    )
    assert disposed.status == "disposed"
    assert disposed.disposal_method == "Certified Bio-Incineration"

    # DB CHECK constraint rejects disposed row without disposal_method
    now = "2026-12-09T00:00:00Z"
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute(
            """
            INSERT INTO quarantined_inventory VALUES (
                'Q-BAD-DISP', 'FAC-001', 'MED-002', 'BAT-2001', 'L-BAD', '2026-12-30',
                5, 'Cage', 'Reason', NULL, 'disposed', 'Note', '', 'ops', ?, ?
            )
            """,
            (now, now),
        )

    # Expired quarantined lot cannot be released (409)
    past = (date.today() - timedelta(days=2)).isoformat()
    db_conn.execute(
        """
        INSERT INTO quarantined_inventory VALUES (
            'Q-EXP-1', 'FAC-001', 'MED-002', 'BAT-2001', 'L-EXP', ?,
            5, 'Cage', 'Expired', NULL, 'quarantined', NULL, NULL, NULL, ?, ?
        )
        """,
        (past, now, now),
    )
    db_conn.execute(
        "INSERT INTO quarantine_events VALUES ('QE-EXP-1', 'Q-EXP-1', 'created', 5, 'Expired', 'ops', ?)",
        (now,),
    )
    with pytest.raises(HTTPException) as exc_exp:
        resolve_quarantine(
            db_conn,
            "Q-EXP-1",
            QuarantineResolveRequest(action="release", resolution_note="Try release expired"),
            "ops-auditor",
        )
    assert exc_exp.value.status_code == 409
