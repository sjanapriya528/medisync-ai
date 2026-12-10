"""Tests for double-count-free Procurement Planning."""

import sqlite3

from app.models.analytics import TransferStatusTransitionRequest
from app.services.ledger import create_auto_proposal_order, transition_transfer_status
from app.services.procurement import compute_procurement_view


def test_procurement_no_double_counting_and_failed_delivery_drop(db_conn: sqlite3.Connection) -> None:
    # Check FAC-001 MED-001 before transfer
    before = [
        r for r in compute_procurement_view(db_conn, "FAC-001").recommendations
        if r.medicine_id == "MED-001"
    ][0]
    assert before.committed_inbound_transfers == 0

    order = create_auto_proposal_order(
        db_conn, "FAC-003", "FAC-001", "MED-001", "BAT-1004", 10, actor="ops-coordinator"
    )
    # Proposed does NOT count as committed inbound
    mid_prop = [r for r in compute_procurement_view(db_conn, "FAC-001").recommendations if r.medicine_id == "MED-001"][0]
    assert mid_prop.committed_inbound_transfers == 0

    # Approved DOES count (+10)
    transition_transfer_status(db_conn, order.id, TransferStatusTransitionRequest(target_status="approved"), "ops-coordinator")
    mid_app = [r for r in compute_procurement_view(db_conn, "FAC-001").recommendations if r.medicine_id == "MED-001"][0]
    assert mid_app.committed_inbound_transfers == 10
    assert mid_app.net_position == before.net_position + 10

    # Dispatch -> still 100
    transition_transfer_status(
        db_conn, order.id,
        TransferStatusTransitionRequest(target_status="in_transit", physical_location_note="Truck 2", responsible_custodian="Carrier 2"),
        "ops-coordinator",
    )
    # Failed delivery -> immediately stops counting in committed_inbound_transfers!
    transition_transfer_status(
        db_conn, order.id,
        TransferStatusTransitionRequest(target_status="failed_delivery", reason="Blocked road", physical_location_note="Hub 2", responsible_custodian="Carrier 2"),
        "ops-coordinator",
    )
    after_fail = [r for r in compute_procurement_view(db_conn, "FAC-001").recommendations if r.medicine_id == "MED-001"][0]
    assert after_fail.committed_inbound_transfers == 0


def test_open_po_scoping_and_no_data_manual_review(db_conn: sqlite3.Connection) -> None:
    from app.models.analytics import CreateProcurementOrderRequest, ProcurementStatusRequest
    from app.services.ledger import create_procurement_order, transition_procurement_status

    base = [r for r in compute_procurement_view(db_conn, "FAC-001").recommendations if r.medicine_id == "MED-003"][0]
    assert base.open_po_qty == 0

    # Draft PO must NOT count in open_po_qty
    po = create_procurement_order(
        db_conn, CreateProcurementOrderRequest(facility_id="FAC-001", medicine_id="MED-003", recommended_qty=10, urgency="critical")
    )
    after_draft = [r for r in compute_procurement_view(db_conn, "FAC-001").recommendations if r.medicine_id == "MED-003"][0]
    assert after_draft.open_po_qty == 0

    # Approved PO DOES count (+10)
    transition_procurement_status(db_conn, po.id, ProcurementStatusRequest(target_status="approved"), "ops-coordinator")
    after_app = [r for r in compute_procurement_view(db_conn, "FAC-001").recommendations if r.medicine_id == "MED-003"][0]
    assert after_app.open_po_qty == 10

    # Cancelled PO drops back to 0
    transition_procurement_status(db_conn, po.id, ProcurementStatusRequest(target_status="cancelled"), "ops-coordinator")
    after_cancel = [r for r in compute_procurement_view(db_conn, "FAC-001").recommendations if r.medicine_id == "MED-003"][0]
    assert after_cancel.open_po_qty == 0

    # no_data SKU (FAC-004 + MED-001) flags manual_review_required = True
    no_data_rec = [r for r in compute_procurement_view(db_conn, "FAC-004").recommendations if r.medicine_id == "MED-001"][0]
    assert no_data_rec.manual_review_required is True
    assert no_data_rec.recommended_qty == 0
