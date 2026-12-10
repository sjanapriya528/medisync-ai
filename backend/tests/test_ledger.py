"""Tests for append-only inventory_movements triggers and reserved-stock protection."""

import sqlite3
from fastapi import HTTPException
import pytest

from app.models.analytics import TransferStatusTransitionRequest
from app.models.inventory import InventoryAdjustRequest
from app.services.ledger import adjust_inventory, create_auto_proposal_order, transition_transfer_status


def test_ledger_immutability_and_reserved_protection(db_conn: sqlite3.Connection) -> None:
    # Triggers prevent UPDATE and DELETE on inventory_movements
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute("UPDATE inventory_movements SET quantity_delta = 999 WHERE id = 'MOV-SEED-0001'")
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute("DELETE FROM inventory_movements WHERE id = 'MOV-SEED-0001'")

    # Reserve 800 on BAT-1004 (880 total -> 80 unreserved)
    order = create_auto_proposal_order(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 200, actor="ops-coordinator"
    )
    transition_transfer_status(db_conn, order.id, TransferStatusTransitionRequest(target_status="approved"), "ops-coordinator")

    # Consumption of 700 would drop on_hand (180) below reserved (200) -> 409
    with pytest.raises(HTTPException) as exc:
        adjust_inventory(
            db_conn,
            InventoryAdjustRequest(batch_id="BAT-1004", movement_type="consumption", quantity_delta=-700, reason="Dispensed"),
            actor="ops-coordinator",
        )
    assert exc.value.status_code == 409


def test_ledger_facade_reexports_modular_submodules() -> None:
    from app.services import ledger, ledger_audit, ledger_mutations, ledger_queries

    assert ledger.adjust_inventory is ledger_mutations.adjust_inventory
    assert ledger.transition_transfer_status is ledger_mutations.transition_transfer_status
    assert ledger.resolve_quarantine is ledger_mutations.resolve_quarantine
    assert ledger._fetch_order_out is ledger_queries.fetch_order_out
    assert ledger.ALLOWED_TRANSFER_TRANSITIONS is ledger_audit.ALLOWED_TRANSFER_TRANSITIONS