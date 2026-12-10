"""Atomic BEGIN IMMEDIATE mutations for inventory, transfers, custody, quarantine, and POs."""

from datetime import date, timedelta
import sqlite3
from typing import Any

from fastapi import HTTPException, status

from app.config import Settings
from app.database import begin_immediate
from app.models.analytics import (
    CreateProcurementOrderRequest,
    ManualRedistributionRequest,
    ProcurementOrderOut,
    ProcurementStatusRequest,
    RedistributionOrderOut,
    TransferStatusTransitionRequest,
)
from app.models.inventory import (
    InventoryAdjustRequest,
    InventoryMovementOut,
    QuarantinedInventoryOut,
    QuarantineResolveRequest,
)
from app.services.ledger_audit import (
    ALLOWED_PO_TRANSITIONS,
    ALLOWED_TRANSFER_TRANSITIONS,
    check_idempotency,
    hash_payload,
    new_id,
    now_iso,
    save_idempotency,
)
from app.services.ledger_queries import fetch_order_out, fetch_procurement_out, fetch_quarantine_out
from app.services.redistribution import (
    ACTIVE_MANUAL_PROPOSAL_STATUSES,
    validate_transfer_constraints,
)


def adjust_inventory(
    conn: sqlite3.Connection,
    req: InventoryAdjustRequest,
    actor: str,
    idempotency_key: str | None = None,
    endpoint: str = "/api/v1/inventory/adjust",
) -> InventoryMovementOut:
    """Atomically adjust batch inventory and append an immutable movement record."""
    req_hash = hash_payload(req.model_dump())
    now_str = now_iso()

    with begin_immediate(conn):
        cached = check_idempotency(conn, idempotency_key, endpoint, actor, req_hash)
        if cached is not None:
            return InventoryMovementOut(**cached)

        batch = conn.execute("SELECT * FROM inventory_batches WHERE id = ?", (req.batch_id,)).fetchone()
        if not batch:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")

        on_hand = int(batch["quantity_on_hand"])
        reserved = int(batch["reserved_quantity"])
        new_on_hand = on_hand + req.quantity_delta

        if new_on_hand < 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Adjustment would result in negative inventory ({new_on_hand}).",
            )
        if new_on_hand < reserved:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot reduce on-hand stock ({new_on_hand}) below reserved quantity ({reserved}).",
            )

        conn.execute(
            "UPDATE inventory_batches SET quantity_on_hand = ?, updated_at = ? WHERE id = ?",
            (new_on_hand, now_str, req.batch_id),
        )

        mov_id = new_id("MOV")
        conn.execute(
            """
            INSERT INTO inventory_movements (
                id, facility_id, medicine_id, batch_id, movement_type,
                quantity_delta, balance_after, reference_id, reason, actor, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                mov_id,
                batch["facility_id"],
                batch["medicine_id"],
                req.batch_id,
                req.movement_type,
                req.quantity_delta,
                new_on_hand,
                None,
                req.reason,
                actor,
                now_str,
            ),
        )
        out = InventoryMovementOut(
            id=mov_id,
            facility_id=batch["facility_id"],
            medicine_id=batch["medicine_id"],
            batch_id=req.batch_id,
            movement_type=req.movement_type,
            quantity_delta=req.quantity_delta,
            balance_after=new_on_hand,
            reference_id=None,
            reason=req.reason,
            actor=actor,
            created_at=now_str,
        )
        save_idempotency(conn, idempotency_key, endpoint, actor, req_hash, 200, out.model_dump(), now_str)
        return out


def create_manual_proposal(
    conn: sqlite3.Connection,
    req: ManualRedistributionRequest,
    actor: str,
    idempotency_key: str | None = None,
    endpoint: str = "/api/v1/intelligence/redistribution/manual",
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Create a manual redistribution proposal with DB-enforced dedup and safety checks."""
    req_hash = hash_payload(req.model_dump())
    now_str = now_iso()

    with begin_immediate(conn):
        cached = check_idempotency(conn, idempotency_key, endpoint, actor, req_hash)
        if cached is not None:
            return cached

        placeholders = ",".join("?" for _ in ACTIVE_MANUAL_PROPOSAL_STATUSES)
        existing = conn.execute(
            f"""
            SELECT * FROM redistribution_orders
            WHERE is_manual_override = 1
              AND source_facility_id = ?
              AND target_facility_id = ?
              AND medicine_id = ?
              AND source_batch_id = ?
              AND status IN ({placeholders})
            """,
            (
                req.source_facility_id,
                req.target_facility_id,
                req.medicine_id,
                req.source_batch_id,
                *ACTIVE_MANUAL_PROPOSAL_STATUSES,
            ),
        ).fetchone()

        if existing:
            same_params = (
                existing["status"] == "proposed"
                and int(existing["quantity"]) == req.quantity
                and existing["donor_min_protected_qty"] == req.donor_min_protected_qty
                and existing["override_reason"] == req.override_reason
                and existing["excess_evidence_note"] == req.excess_evidence_note
            )
            if same_params:
                order_out = fetch_order_out(conn, existing["id"])
                resp = {"deduplicated": True, "order": order_out.model_dump()}
                save_idempotency(conn, idempotency_key, endpoint, actor, req_hash, 200, resp, now_str)
                return resp
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"An active manual proposal ({existing['id']}, status={existing['status']}) already exists for this batch and route.",
            )

        valid, reason, dist_km, transit_days = validate_transfer_constraints(
            conn,
            source_facility_id=req.source_facility_id,
            target_facility_id=req.target_facility_id,
            medicine_id=req.medicine_id,
            source_batch_id=req.source_batch_id,
            quantity=req.quantity,
            is_manual_override=True,
            donor_min_protected_qty=req.donor_min_protected_qty,
            settings=settings,
        )
        if not valid:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=reason)

        med = conn.execute("SELECT unit_cost_usd FROM medicines WHERE id = ?", (req.medicine_id,)).fetchone()
        savings = round(req.quantity * float(med["unit_cost_usd"]), 2) if med else 0.0
        order_id = new_id("ORD")

        conn.execute(
            """
            INSERT INTO redistribution_orders (
                id, source_facility_id, target_facility_id, medicine_id,
                source_batch_id, destination_batch_id, quantity, distance_km,
                estimated_transit_days, estimated_savings_usd, is_manual_override,
                donor_min_protected_qty, override_reason, excess_evidence_note,
                proposed_by, approved_by, status, physical_location,
                inspection_passed, inspection_note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, 1, ?, ?, ?, ?, NULL, 'proposed', 'donor_facility', NULL, NULL, ?, ?)
            """,
            (
                order_id,
                req.source_facility_id,
                req.target_facility_id,
                req.medicine_id,
                req.source_batch_id,
                req.quantity,
                dist_km,
                transit_days,
                savings,
                req.donor_min_protected_qty,
                req.override_reason,
                req.excess_evidence_note,
                actor,
                now_str,
                now_str,
            ),
        )
        order_out = fetch_order_out(conn, order_id)
        resp = {"deduplicated": False, "order": order_out.model_dump()}
        save_idempotency(conn, idempotency_key, endpoint, actor, req_hash, 200, resp, now_str)
        return resp


def create_auto_proposal_order(
    conn: sqlite3.Connection,
    source_facility_id: str,
    target_facility_id: str,
    medicine_id: str,
    source_batch_id: str,
    quantity: int,
    actor: str,
    settings: Settings | None = None,
) -> RedistributionOrderOut:
    """Persist an automated redistribution proposal after validating all safety rules."""
    now_str = now_iso()
    with begin_immediate(conn):
        valid, reason, dist_km, transit_days = validate_transfer_constraints(
            conn,
            source_facility_id=source_facility_id,
            target_facility_id=target_facility_id,
            medicine_id=medicine_id,
            source_batch_id=source_batch_id,
            quantity=quantity,
            is_manual_override=False,
            settings=settings,
        )
        if not valid:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=reason)

        med = conn.execute("SELECT unit_cost_usd FROM medicines WHERE id = ?", (medicine_id,)).fetchone()
        savings = round(quantity * float(med["unit_cost_usd"]), 2) if med else 0.0
        order_id = new_id("ORD")
        conn.execute(
            """
            INSERT INTO redistribution_orders (
                id, source_facility_id, target_facility_id, medicine_id,
                source_batch_id, destination_batch_id, quantity, distance_km,
                estimated_transit_days, estimated_savings_usd, is_manual_override,
                donor_min_protected_qty, override_reason, excess_evidence_note,
                proposed_by, approved_by, status, physical_location,
                inspection_passed, inspection_note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, 0, NULL, NULL, NULL, ?, NULL, 'proposed', 'donor_facility', NULL, NULL, ?, ?)
            """,
            (
                order_id,
                source_facility_id,
                target_facility_id,
                medicine_id,
                source_batch_id,
                quantity,
                dist_km,
                transit_days,
                savings,
                actor,
                now_str,
                now_str,
            ),
        )
        return fetch_order_out(conn, order_id)


def transition_transfer_status(
    conn: sqlite3.Connection,
    order_id: str,
    req: TransferStatusTransitionRequest,
    actor: str,
    idempotency_key: str | None = None,
    endpoint: str | None = None,
    settings: Settings | None = None,
) -> RedistributionOrderOut:
    """Execute atomic transfer state machine transitions, reservations, custody, and quarantine."""
    ep = endpoint or f"/api/v1/intelligence/redistribution/{order_id}/status"
    req_hash = hash_payload(req.model_dump())
    now_str = now_iso()
    today = date.today()

    with begin_immediate(conn):
        cached = check_idempotency(conn, idempotency_key, ep, actor, req_hash)
        if cached is not None:
            return RedistributionOrderOut(**cached)

        order = conn.execute("SELECT * FROM redistribution_orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Redistribution order not found.")

        cur_status = str(order["status"])
        target = req.target_status
        if target not in ALLOWED_TRANSFER_TRANSITIONS.get(cur_status, set()):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Transition '{cur_status}' -> '{target}' is not allowed.",
            )

        qty = int(order["quantity"])
        src_batch_id = str(order["source_batch_id"])
        src_batch = conn.execute("SELECT * FROM inventory_batches WHERE id = ?", (src_batch_id,)).fetchone()
        if not src_batch:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source batch not found.")

        if target == "approved":
            valid, reason, _d, _t = validate_transfer_constraints(
                conn,
                source_facility_id=order["source_facility_id"],
                target_facility_id=order["target_facility_id"],
                medicine_id=order["medicine_id"],
                source_batch_id=src_batch_id,
                quantity=qty,
                is_manual_override=bool(order["is_manual_override"]),
                donor_min_protected_qty=order["donor_min_protected_qty"],
                as_of_date=today,
                settings=settings,
            )
            if not valid:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=reason)

            res_upd = conn.execute(
                """
                UPDATE inventory_batches
                SET reserved_quantity = reserved_quantity + ?, updated_at = ?
                WHERE id = ? AND (quantity_on_hand - reserved_quantity) >= ?
                """,
                (qty, now_str, src_batch_id, qty),
            )
            if res_upd.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Failed to reserve donor stock atomically.")

            upd = conn.execute(
                "UPDATE redistribution_orders SET status = 'approved', approved_by = ?, updated_at = ? WHERE id = ? AND status = 'proposed'",
                (actor, now_str, order_id),
            )
            if upd.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent status modification detected.")

        elif target == "rejected":
            upd = conn.execute(
                "UPDATE redistribution_orders SET status = 'rejected', updated_at = ? WHERE id = ? AND status = 'proposed'",
                (now_str, order_id),
            )
            if upd.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent status modification detected.")

        elif target == "cancelled":
            rel = conn.execute(
                "UPDATE inventory_batches SET reserved_quantity = reserved_quantity - ?, updated_at = ? WHERE id = ? AND reserved_quantity >= ?",
                (qty, now_str, src_batch_id, qty),
            )
            if rel.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Failed to release reservation atomically.")
            upd = conn.execute(
                "UPDATE redistribution_orders SET status = 'cancelled', updated_at = ? WHERE id = ? AND status = 'approved'",
                (now_str, order_id),
            )
            if upd.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent status modification detected.")

        elif target == "in_transit":
            new_on_hand = int(src_batch["quantity_on_hand"]) - qty
            ded = conn.execute(
                """
                UPDATE inventory_batches
                SET quantity_on_hand = quantity_on_hand - ?, reserved_quantity = reserved_quantity - ?, updated_at = ?
                WHERE id = ? AND quantity_on_hand >= ? AND reserved_quantity >= ?
                """,
                (qty, qty, now_str, src_batch_id, qty, qty),
            )
            if ded.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Insufficient reserved stock for dispatch.")

            upd = conn.execute(
                "UPDATE redistribution_orders SET status = 'in_transit', physical_location = 'in_transit_outbound', updated_at = ? WHERE id = ? AND status = 'approved'",
                (now_str, order_id),
            )
            if upd.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent status modification detected.")

            conn.execute(
                """
                INSERT INTO inventory_movements (
                    id, facility_id, medicine_id, batch_id, movement_type,
                    quantity_delta, balance_after, reference_id, reason, actor, created_at
                ) VALUES (?, ?, ?, ?, 'transfer_out', ?, ?, ?, ?, ?, ?)
                """,
                (new_id("MOV"), order["source_facility_id"], order["medicine_id"], src_batch_id, -qty, new_on_hand, order_id, f"Dispatched outbound transfer {order_id}", actor, now_str),
            )
            conn.execute(
                """
                INSERT INTO custody_events (
                    id, transfer_id, batch_id, medicine_id, quantity, custody_state,
                    physical_location, responsible_custodian, event_notes, actor, event_timestamp
                ) VALUES (?, ?, ?, ?, ?, 'in_transit_outbound', ?, ?, ?, ?, ?)
                """,
                (new_id("CUST"), order_id, src_batch_id, order["medicine_id"], qty, req.physical_location_note, req.responsible_custodian, req.reason or "Outbound transfer dispatched", actor, now_str),
            )

        elif target == "completed":
            existing_dest = conn.execute(
                "SELECT * FROM inventory_batches WHERE facility_id = ? AND medicine_id = ? AND lot_number = ? AND expiry_date = ? AND origin_batch_id = ?",
                (order["target_facility_id"], order["medicine_id"], src_batch["lot_number"], src_batch["expiry_date"], src_batch_id),
            ).fetchone()

            if existing_dest:
                dest_batch_id = str(existing_dest["id"])
                dest_new_balance = int(existing_dest["quantity_on_hand"]) + qty
                conn.execute(
                    "UPDATE inventory_batches SET quantity_on_hand = ?, updated_at = ? WHERE id = ?",
                    (dest_new_balance, now_str, dest_batch_id),
                )
            else:
                dest_batch_id = new_id("BAT")
                dest_new_balance = qty
                conn.execute(
                    """
                    INSERT INTO inventory_batches (
                        id, facility_id, medicine_id, lot_number, quantity_on_hand,
                        reserved_quantity, received_date, expiry_date, origin_batch_id, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                    """,
                    (dest_batch_id, order["target_facility_id"], order["medicine_id"], src_batch["lot_number"], qty, today.isoformat(), src_batch["expiry_date"], src_batch_id, now_str),
                )

            upd = conn.execute(
                "UPDATE redistribution_orders SET status = 'completed', physical_location = 'recipient_facility', destination_batch_id = ?, updated_at = ? WHERE id = ? AND status = 'in_transit'",
                (dest_batch_id, now_str, order_id),
            )
            if upd.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent status modification detected.")

            conn.execute(
                """
                INSERT INTO inventory_movements (
                    id, facility_id, medicine_id, batch_id, movement_type,
                    quantity_delta, balance_after, reference_id, reason, actor, created_at
                ) VALUES (?, ?, ?, ?, 'transfer_in', ?, ?, ?, ?, ?, ?)
                """,
                (new_id("MOV"), order["target_facility_id"], order["medicine_id"], dest_batch_id, qty, dest_new_balance, order_id, f"Received inbound transfer {order_id} from {order['source_facility_id']}", actor, now_str),
            )
            conn.execute(
                """
                INSERT INTO custody_events (
                    id, transfer_id, batch_id, medicine_id, quantity, custody_state,
                    physical_location, responsible_custodian, event_notes, actor, event_timestamp
                ) VALUES (?, ?, ?, ?, ?, 'recipient_facility', ?, ?, ?, ?, ?)
                """,
                (new_id("CUST"), order_id, dest_batch_id, order["medicine_id"], qty, req.physical_location_note or f"Receiving Dock - {order['target_facility_id']}", req.responsible_custodian or f"Receiving Team ({order['target_facility_id']})", req.reason or "Transfer delivered and received at destination facility", actor, now_str),
            )

        elif target == "failed_delivery":
            upd = conn.execute(
                "UPDATE redistribution_orders SET status = 'failed_delivery', physical_location = 'carrier_hold_failed_delivery', updated_at = ? WHERE id = ? AND status = 'in_transit'",
                (now_str, order_id),
            )
            if upd.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent status modification detected.")

            conn.execute(
                """
                INSERT INTO custody_events (
                    id, transfer_id, batch_id, medicine_id, quantity, custody_state,
                    physical_location, responsible_custodian, event_notes, actor, event_timestamp
                ) VALUES (?, ?, ?, ?, ?, 'carrier_hold_failed_delivery', ?, ?, ?, ?, ?)
                """,
                (new_id("CUST"), order_id, src_batch_id, order["medicine_id"], qty, req.physical_location_note, req.responsible_custodian, req.reason or "Delivery failed; held by carrier", actor, now_str),
            )

        elif target == "return_in_transit":
            upd = conn.execute(
                "UPDATE redistribution_orders SET status = 'return_in_transit', physical_location = 'in_transit_return', updated_at = ? WHERE id = ? AND status = 'failed_delivery'",
                (now_str, order_id),
            )
            if upd.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent status modification detected.")

            conn.execute(
                """
                INSERT INTO custody_events (
                    id, transfer_id, batch_id, medicine_id, quantity, custody_state,
                    physical_location, responsible_custodian, event_notes, actor, event_timestamp
                ) VALUES (?, ?, ?, ?, ?, 'in_transit_return', ?, ?, ?, ?, ?)
                """,
                (new_id("CUST"), order_id, src_batch_id, order["medicine_id"], qty, req.physical_location_note, req.responsible_custodian, req.reason or "Return shipment in transit to donor facility", actor, now_str),
            )

        elif target == "returned_to_origin":
            unexpired = date.fromisoformat(src_batch["expiry_date"]) > today
            passed = bool(req.inspection_passed) and unexpired
            new_loc = "donor_returned_inspected" if passed else "donor_quarantine"

            upd = conn.execute(
                "UPDATE redistribution_orders SET status = 'returned_to_origin', physical_location = ?, inspection_passed = ?, inspection_note = ?, updated_at = ? WHERE id = ? AND status = 'return_in_transit'",
                (new_loc, 1 if passed else 0, req.inspection_note, now_str, order_id),
            )
            if upd.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent status modification detected.")

            conn.execute(
                """
                INSERT INTO custody_events (
                    id, transfer_id, batch_id, medicine_id, quantity, custody_state,
                    physical_location, responsible_custodian, event_notes, actor, event_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (new_id("CUST"), order_id, src_batch_id, order["medicine_id"], qty, new_loc, req.physical_location_note or f"{order['source_facility_id']} Receiving/QA", req.responsible_custodian or f"QA Inspector ({actor})", req.inspection_note, actor, now_str),
            )

            if passed:
                restocked_balance = int(src_batch["quantity_on_hand"]) + qty
                conn.execute("UPDATE inventory_batches SET quantity_on_hand = ?, updated_at = ? WHERE id = ?", (restocked_balance, now_str, src_batch_id))
                conn.execute(
                    """
                    INSERT INTO inventory_movements (
                        id, facility_id, medicine_id, batch_id, movement_type,
                        quantity_delta, balance_after, reference_id, reason, actor, created_at
                    ) VALUES (?, ?, ?, ?, 'return_receipt', ?, ?, ?, ?, ?, ?)
                    """,
                    (new_id("MOV"), order["source_facility_id"], order["medicine_id"], src_batch_id, qty, restocked_balance, order_id, f"Returned and passed inspection: {req.inspection_note}", actor, now_str),
                )
            else:
                quar_id = new_id("QUAR")
                q_loc = req.quarantine_location or f"{order['source_facility_id']} Quarantine Bay"
                q_reason = (
                    req.inspection_note
                    if req.inspection_passed is False
                    else f"Expired on return ({src_batch['expiry_date']}): {req.inspection_note}"
                )
                conn.execute(
                    """
                    INSERT INTO quarantined_inventory (
                        id, facility_id, medicine_id, batch_id, lot_number, expiry_date,
                        quantity, quarantine_location, reason, source_transfer_id, status,
                        resolution_note, disposal_method, resolved_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'quarantined', NULL, NULL, NULL, ?, ?)
                    """,
                    (quar_id, order["source_facility_id"], order["medicine_id"], src_batch_id, src_batch["lot_number"], src_batch["expiry_date"], qty, q_loc, q_reason, order_id, now_str, now_str),
                )
                conn.execute(
                    "INSERT INTO quarantine_events (id, quarantine_id, event_type, quantity, reason, actor, event_timestamp) VALUES (?, ?, 'created', ?, ?, ?, ?)",
                    (new_id("QEVT"), quar_id, qty, q_reason, actor, now_str),
                )
                conn.execute(
                    """
                    INSERT INTO inventory_movements (
                        id, facility_id, medicine_id, batch_id, movement_type,
                        quantity_delta, balance_after, reference_id, reason, actor, created_at
                    ) VALUES (?, ?, ?, ?, 'return_quarantine', 0, ?, ?, ?, ?, ?)
                    """,
                    (new_id("MOV"), order["source_facility_id"], order["medicine_id"], src_batch_id, int(src_batch["quantity_on_hand"]), quar_id, f"Returned stock quarantined ({quar_id}): {q_reason}", actor, now_str),
                )

        order_out = fetch_order_out(conn, order_id)
        save_idempotency(conn, idempotency_key, ep, actor, req_hash, 200, order_out.model_dump(), now_str)
        return order_out


def resolve_quarantine(
    conn: sqlite3.Connection,
    quarantine_id: str,
    req: QuarantineResolveRequest,
    actor: str,
    idempotency_key: str | None = None,
    endpoint: str | None = None,
) -> QuarantinedInventoryOut:
    """Execute audited quarantine reinspection, release, or disposal."""
    ep = endpoint or f"/api/v1/inventory/quarantine/{quarantine_id}/resolve"
    req_hash = hash_payload(req.model_dump())
    now_str = now_iso()
    today = date.today()

    with begin_immediate(conn):
        cached = check_idempotency(conn, idempotency_key, ep, actor, req_hash)
        if cached is not None:
            return QuarantinedInventoryOut(**cached)

        q = conn.execute("SELECT * FROM quarantined_inventory WHERE id = ?", (quarantine_id,)).fetchone()
        if not q:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quarantined lot not found.")
        if q["status"] != "quarantined":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Quarantined lot is already in terminal status '{q['status']}'.")

        qty = int(q["quantity"])
        batch = conn.execute("SELECT * FROM inventory_batches WHERE id = ?", (q["batch_id"],)).fetchone()
        if not batch:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked batch not found.")

        if req.action == "reinspect":
            conn.execute("UPDATE quarantined_inventory SET updated_at = ? WHERE id = ? AND status = 'quarantined'", (now_str, quarantine_id))
            conn.execute(
                "INSERT INTO quarantine_events (id, quarantine_id, event_type, quantity, reason, actor, event_timestamp) VALUES (?, ?, 'reinspected', ?, ?, ?, ?)",
                (new_id("QEVT"), quarantine_id, qty, req.resolution_note, actor, now_str),
            )

        elif req.action == "release":
            if date.fromisoformat(q["expiry_date"]) <= today:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot release expired quarantined stock back to usable inventory.")
            upd = conn.execute(
                "UPDATE quarantined_inventory SET status = 'released', resolution_note = ?, resolved_by = ?, updated_at = ? WHERE id = ? AND status = 'quarantined'",
                (req.resolution_note, actor, now_str, quarantine_id),
            )
            if upd.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent quarantine resolution detected.")

            new_balance = int(batch["quantity_on_hand"]) + qty
            conn.execute("UPDATE inventory_batches SET quantity_on_hand = ?, updated_at = ? WHERE id = ?", (new_balance, now_str, q["batch_id"]))
            conn.execute(
                "INSERT INTO quarantine_events (id, quarantine_id, event_type, quantity, reason, actor, event_timestamp) VALUES (?, ?, 'released', ?, ?, ?, ?)",
                (new_id("QEVT"), quarantine_id, qty, req.resolution_note, actor, now_str),
            )
            conn.execute(
                """
                INSERT INTO inventory_movements (
                    id, facility_id, medicine_id, batch_id, movement_type,
                    quantity_delta, balance_after, reference_id, reason, actor, created_at
                ) VALUES (?, ?, ?, ?, 'quarantine_release', ?, ?, ?, ?, ?, ?)
                """,
                (new_id("MOV"), q["facility_id"], q["medicine_id"], q["batch_id"], qty, new_balance, quarantine_id, f"Quarantine released: {req.resolution_note}", actor, now_str),
            )

        elif req.action == "dispose":
            upd = conn.execute(
                "UPDATE quarantined_inventory SET status = 'disposed', resolution_note = ?, disposal_method = ?, resolved_by = ?, updated_at = ? WHERE id = ? AND status = 'quarantined'",
                (req.resolution_note, req.disposal_method, actor, now_str, quarantine_id),
            )
            if upd.rowcount != 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent quarantine resolution detected.")

            conn.execute(
                "INSERT INTO quarantine_events (id, quarantine_id, event_type, quantity, reason, actor, event_timestamp) VALUES (?, ?, 'disposed', ?, ?, ?, ?)",
                (new_id("QEVT"), quarantine_id, qty, f"{req.disposal_method}: {req.resolution_note}", actor, now_str),
            )
            conn.execute(
                """
                INSERT INTO inventory_movements (
                    id, facility_id, medicine_id, batch_id, movement_type,
                    quantity_delta, balance_after, reference_id, reason, actor, created_at
                ) VALUES (?, ?, ?, ?, 'quarantine_disposal', 0, ?, ?, ?, ?, ?)
                """,
                (new_id("MOV"), q["facility_id"], q["medicine_id"], q["batch_id"], int(batch["quantity_on_hand"]), quarantine_id, f"Quarantine disposed ({req.disposal_method}): {req.resolution_note}", actor, now_str),
            )

        out = fetch_quarantine_out(conn, quarantine_id)
        save_idempotency(conn, idempotency_key, ep, actor, req_hash, 200, out.model_dump(), now_str)
        return out


def create_procurement_order(
    conn: sqlite3.Connection,
    req: CreateProcurementOrderRequest,
) -> ProcurementOrderOut:
    """Create a draft procurement order."""
    now_str = now_iso()
    with begin_immediate(conn):
        fac = conn.execute("SELECT name FROM facilities WHERE id = ?", (req.facility_id,)).fetchone()
        med = conn.execute("SELECT name, unit_cost_usd FROM medicines WHERE id = ?", (req.medicine_id,)).fetchone()
        if not fac or not med:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility or medicine not found.")
        po_id = new_id("PO")
        est_cost = round(req.recommended_qty * float(med["unit_cost_usd"]), 2)
        conn.execute(
            """
            INSERT INTO procurement_orders (
                id, facility_id, medicine_id, recommended_qty, estimated_cost_usd,
                urgency, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, ?)
            """,
            (po_id, req.facility_id, req.medicine_id, req.recommended_qty, est_cost, req.urgency, now_str, now_str),
        )
        return fetch_procurement_out(conn, po_id)


def transition_procurement_status(
    conn: sqlite3.Connection,
    po_id: str,
    req: ProcurementStatusRequest,
    actor: str,
) -> ProcurementOrderOut:
    """Transition PO status; 'received' creates a new inventory batch and writes receipt movement."""
    now_str = now_iso()
    today = date.today()
    with begin_immediate(conn):
        po = conn.execute("SELECT * FROM procurement_orders WHERE id = ?", (po_id,)).fetchone()
        if not po:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Procurement order not found.")
        cur_status = str(po["status"])
        if req.target_status not in ALLOWED_PO_TRANSITIONS.get(cur_status, set()):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"PO transition '{cur_status}' -> '{req.target_status}' is not allowed.")

        upd = conn.execute(
            "UPDATE procurement_orders SET status = ?, updated_at = ? WHERE id = ? AND status = ?",
            (req.target_status, now_str, po_id, cur_status),
        )
        if upd.rowcount != 1:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent PO modification detected.")

        if req.target_status == "received":
            med = conn.execute("SELECT shelf_life_days FROM medicines WHERE id = ?", (po["medicine_id"],)).fetchone()
            shelf_days = int(med["shelf_life_days"]) if med else 365
            batch_id = new_id("BAT")
            lot_no = f"LOT-PO-{po_id[-4:]}"
            qty = int(po["recommended_qty"])
            exp_date = (today + timedelta(days=shelf_days)).isoformat()
            conn.execute(
                """
                INSERT INTO inventory_batches (
                    id, facility_id, medicine_id, lot_number, quantity_on_hand,
                    reserved_quantity, received_date, expiry_date, origin_batch_id, updated_at
                ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, NULL, ?)
                """,
                (batch_id, po["facility_id"], po["medicine_id"], lot_no, qty, today.isoformat(), exp_date, now_str),
            )
            conn.execute(
                """
                INSERT INTO inventory_movements (
                    id, facility_id, medicine_id, batch_id, movement_type,
                    quantity_delta, balance_after, reference_id, reason, actor, created_at
                ) VALUES (?, ?, ?, ?, 'receipt', ?, ?, ?, ?, ?, ?)
                """,
                (new_id("MOV"), po["facility_id"], po["medicine_id"], batch_id, qty, qty, po_id, req.reason or f"Procurement order {po_id} received", actor, now_str),
            )

        return fetch_procurement_out(conn, po_id)
