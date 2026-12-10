"""Inventory, append-only movement ledger, and quarantine management router."""

from datetime import date
from fastapi import APIRouter, Depends, Header, Query

from app.config import Settings, get_settings
from app.database import get_connection
from app.models.inventory import (
    InventoryAdjustRequest,
    InventoryBatchOut,
    InventoryMovementOut,
    QuarantinedInventoryOut,
    QuarantineEventOut,
    QuarantineResolveRequest,
)
from app.security.auth import require_operator
from app.services.ledger import adjust_inventory, resolve_quarantine

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.get("", response_model=list[InventoryBatchOut])
def list_inventory_batches(
    facility_id: str | None = None,
    medicine_id: str | None = None,
    category: str | None = None,
    settings: Settings = Depends(get_settings),
) -> list[InventoryBatchOut]:
    """List batch-level inventory with available and expiry metrics."""
    conn = get_connection(settings.db_path)
    today = date.today()
    try:
        query = """
            SELECT b.*, f.name AS facility_name, m.name AS medicine_name,
                   m.unit, m.criticality, m.requires_cold_chain, m.category
            FROM inventory_batches b
            JOIN facilities f ON f.id = b.facility_id
            JOIN medicines m ON m.id = b.medicine_id
            WHERE 1 = 1
        """
        params: list[str] = []
        if facility_id:
            query += " AND b.facility_id = ?"
            params.append(facility_id)
        if medicine_id:
            query += " AND b.medicine_id = ?"
            params.append(medicine_id)
        if category:
            query += " AND m.category = ?"
            params.append(category)
        query += " ORDER BY b.expiry_date ASC"

        rows = conn.execute(query, params).fetchall()
        out: list[InventoryBatchOut] = []
        for r in rows:
            days = (date.fromisoformat(r["expiry_date"]) - today).days
            on_hand = int(r["quantity_on_hand"])
            res = int(r["reserved_quantity"])
            out.append(
                InventoryBatchOut(
                    id=r["id"],
                    facility_id=r["facility_id"],
                    facility_name=r["facility_name"],
                    medicine_id=r["medicine_id"],
                    medicine_name=r["medicine_name"],
                    unit=r["unit"],
                    criticality=r["criticality"],
                    requires_cold_chain=bool(r["requires_cold_chain"]),
                    lot_number=r["lot_number"],
                    quantity_on_hand=on_hand,
                    reserved_quantity=res,
                    available_quantity=on_hand - res,
                    received_date=r["received_date"],
                    expiry_date=r["expiry_date"],
                    days_to_expiry=days,
                    is_expired=days <= 0,
                    origin_batch_id=r["origin_batch_id"],
                    updated_at=r["updated_at"],
                )
            )
        return out
    finally:
        conn.close()


@router.get("/movements", response_model=list[InventoryMovementOut])
def list_inventory_movements(
    facility_id: str | None = None,
    medicine_id: str | None = None,
    movement_type: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    settings: Settings = Depends(get_settings),
) -> list[InventoryMovementOut]:
    """Read-only view of the append-only facility inventory movement ledger."""
    conn = get_connection(settings.db_path)
    try:
        query = "SELECT * FROM inventory_movements WHERE 1 = 1"
        params: list[object] = []
        if facility_id:
            query += " AND facility_id = ?"
            params.append(facility_id)
        if medicine_id:
            query += " AND medicine_id = ?"
            params.append(medicine_id)
        if movement_type:
            query += " AND movement_type = ?"
            params.append(movement_type)
        query += " ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        rows = conn.execute(query, params).fetchall()
        return [InventoryMovementOut(**dict(r)) for r in rows]
    finally:
        conn.close()


@router.post("/adjust", response_model=InventoryMovementOut)
def post_inventory_adjustment(
    req: InventoryAdjustRequest,
    actor: str = Depends(require_operator),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    settings: Settings = Depends(get_settings),
) -> InventoryMovementOut:
    """Atomically record a receipt, consumption, or adjustment."""
    conn = get_connection(settings.db_path)
    try:
        return adjust_inventory(conn, req, actor=actor, idempotency_key=idempotency_key)
    finally:
        conn.close()


@router.get("/quarantine", response_model=list[QuarantinedInventoryOut])
def list_quarantined_inventory(
    facility_id: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    settings: Settings = Depends(get_settings),
) -> list[QuarantinedInventoryOut]:
    """List quarantined inventory records."""
    conn = get_connection(settings.db_path)
    try:
        query = """
            SELECT q.*, f.name AS facility_name, m.name AS medicine_name
            FROM quarantined_inventory q
            JOIN facilities f ON f.id = q.facility_id
            JOIN medicines m ON m.id = q.medicine_id
            WHERE 1 = 1
        """
        params: list[str] = []
        if facility_id:
            query += " AND q.facility_id = ?"
            params.append(facility_id)
        if status_filter:
            query += " AND q.status = ?"
            params.append(status_filter)
        query += " ORDER BY q.created_at DESC"
        rows = conn.execute(query, params).fetchall()
        return [QuarantinedInventoryOut(**dict(r)) for r in rows]
    finally:
        conn.close()


@router.get("/quarantine/{quarantine_id}/events", response_model=list[QuarantineEventOut])
def list_quarantine_events(
    quarantine_id: str,
    settings: Settings = Depends(get_settings),
) -> list[QuarantineEventOut]:
    """Return the append-only quarantine_events audit history for a quarantined lot."""
    conn = get_connection(settings.db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM quarantine_events WHERE quarantine_id = ? ORDER BY event_timestamp ASC, rowid ASC",
            (quarantine_id,),
        ).fetchall()
        return [QuarantineEventOut(**dict(r)) for r in rows]
    finally:
        conn.close()


@router.post("/quarantine/{quarantine_id}/resolve", response_model=QuarantinedInventoryOut)
def post_resolve_quarantine(
    quarantine_id: str,
    req: QuarantineResolveRequest,
    actor: str = Depends(require_operator),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    settings: Settings = Depends(get_settings),
) -> QuarantinedInventoryOut:
    """Reinspect, release, or dispose a quarantined lot atomically."""
    conn = get_connection(settings.db_path)
    try:
        return resolve_quarantine(conn, quarantine_id, req, actor=actor, idempotency_key=idempotency_key)
    finally:
        conn.close()
