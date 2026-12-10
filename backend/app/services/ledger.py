"""Backward-compatible facade re-exporting ledger audit, query, and mutation modules."""

from app.services.ledger_audit import (
    ALLOWED_PO_TRANSITIONS,
    ALLOWED_TRANSFER_TRANSITIONS,
    check_idempotency as _check_idempotency,
    hash_payload as _hash_payload,
    new_id as _new_id,
    now_iso as _now_iso,
    save_idempotency as _save_idempotency,
)
from app.services.ledger_mutations import (
    adjust_inventory,
    create_auto_proposal_order,
    create_manual_proposal,
    create_procurement_order,
    resolve_quarantine,
    transition_procurement_status,
    transition_transfer_status,
)
from app.services.ledger_queries import (
    fetch_order_out as _fetch_order_out,
    fetch_procurement_out,
    fetch_quarantine_out,
)

__all__ = [
    "ALLOWED_PO_TRANSITIONS",
    "ALLOWED_TRANSFER_TRANSITIONS",
    "_check_idempotency",
    "_fetch_order_out",
    "_hash_payload",
    "_new_id",
    "_now_iso",
    "_save_idempotency",
    "adjust_inventory",
    "create_auto_proposal_order",
    "create_manual_proposal",
    "create_procurement_order",
    "fetch_procurement_out",
    "fetch_quarantine_out",
    "resolve_quarantine",
    "transition_procurement_status",
    "transition_transfer_status",
]
