"""Intelligence router for Stockouts, Expiry, Redistribution, Custody, and Procurement."""

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.database import get_connection
from app.models.analytics import (
    CreateProcurementOrderRequest,
    ExpirySummaryResponse,
    ManualRedistributionRequest,
    ProcurementListResponse,
    ProcurementOrderOut,
    ProcurementStatusRequest,
    RedistributionListResponse,
    RedistributionOrderOut,
    StockoutForecastItem,
    TransferStatusTransitionRequest,
)
from app.models.inventory import CustodyEventOut
from app.security.auth import require_operator
from app.services.expiry import compute_expiry_intelligence
from app.services.forecasting import compute_stockout_forecasts
from app.services.ledger import (
    create_auto_proposal_order,
    create_manual_proposal,
    create_procurement_order,
    transition_procurement_status,
    transition_transfer_status,
)
from app.services.procurement import compute_procurement_view
from app.services.redistribution import generate_redistribution_view

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


class CreateAutoOrderRequest(BaseModel):
    source_facility_id: str = Field(min_length=1, max_length=64)
    target_facility_id: str = Field(min_length=1, max_length=64)
    medicine_id: str = Field(min_length=1, max_length=64)
    source_batch_id: str = Field(min_length=1, max_length=64)
    quantity: int = Field(gt=0, le=1_000_000)


@router.get("/stockouts", response_model=list[StockoutForecastItem])
def get_stockouts(
    facility_id: str | None = None,
    medicine_id: str | None = None,
    settings: Settings = Depends(get_settings),
) -> list[StockoutForecastItem]:
    """Return predictive stockout forecasts and confidence metadata."""
    conn = get_connection(settings.db_path)
    try:
        return compute_stockout_forecasts(conn, facility_id=facility_id, medicine_id=medicine_id)
    finally:
        conn.close()


@router.get("/expiry", response_model=ExpirySummaryResponse)
def get_expiry(
    facility_id: str | None = None,
    medicine_id: str | None = None,
    settings: Settings = Depends(get_settings),
) -> ExpirySummaryResponse:
    """Return FEFO expiry risk buckets and value at risk."""
    conn = get_connection(settings.db_path)
    try:
        return compute_expiry_intelligence(conn, facility_id=facility_id, medicine_id=medicine_id)
    finally:
        conn.close()


@router.get("/redistribution", response_model=RedistributionListResponse)
def get_redistribution(
    facility_id: str | None = None,
    settings: Settings = Depends(get_settings),
) -> RedistributionListResponse:
    """Return constraint-validated transfer proposals and persisted orders."""
    conn = get_connection(settings.db_path)
    try:
        return generate_redistribution_view(conn, facility_id=facility_id, settings=settings)
    finally:
        conn.close()


@router.post("/redistribution/propose", response_model=RedistributionOrderOut)
def post_create_auto_proposal(
    req: CreateAutoOrderRequest,
    actor: str = Depends(require_operator),
    settings: Settings = Depends(get_settings),
) -> RedistributionOrderOut:
    """Persist a validated automated redistribution proposal as an order."""
    conn = get_connection(settings.db_path)
    try:
        return create_auto_proposal_order(
            conn,
            source_facility_id=req.source_facility_id,
            target_facility_id=req.target_facility_id,
            medicine_id=req.medicine_id,
            source_batch_id=req.source_batch_id,
            quantity=req.quantity,
            actor=actor,
            settings=settings,
        )
    finally:
        conn.close()


@router.post("/redistribution/manual")
def post_manual_redistribution(
    req: ManualRedistributionRequest,
    actor: str = Depends(require_operator),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    """Create a manual redistribution proposal with protected donor floor & evidence."""
    conn = get_connection(settings.db_path)
    try:
        return create_manual_proposal(conn, req, actor=actor, idempotency_key=idempotency_key, settings=settings)
    finally:
        conn.close()


@router.post("/redistribution/{order_id}/status", response_model=RedistributionOrderOut)
def post_transfer_status(
    order_id: str,
    req: TransferStatusTransitionRequest,
    actor: str = Depends(require_operator),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    settings: Settings = Depends(get_settings),
) -> RedistributionOrderOut:
    """Transition a redistribution order atomically across the lifecycle."""
    conn = get_connection(settings.db_path)
    try:
        return transition_transfer_status(
            conn, order_id, req, actor=actor, idempotency_key=idempotency_key, settings=settings
        )
    finally:
        conn.close()


@router.get("/redistribution/{order_id}/custody", response_model=list[CustodyEventOut])
def get_transfer_custody(
    order_id: str,
    settings: Settings = Depends(get_settings),
) -> list[CustodyEventOut]:
    """Return the append-only off-site custody timeline for a transfer."""
    conn = get_connection(settings.db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM custody_events WHERE transfer_id = ? ORDER BY event_timestamp ASC, rowid ASC",
            (order_id,),
        ).fetchall()
        return [CustodyEventOut(**dict(r)) for r in rows]
    finally:
        conn.close()


@router.get("/procurement", response_model=ProcurementListResponse)
def get_procurement(
    facility_id: str | None = None,
    settings: Settings = Depends(get_settings),
) -> ProcurementListResponse:
    """Return double-count-free procurement recommendations and POs."""
    conn = get_connection(settings.db_path)
    try:
        return compute_procurement_view(conn, facility_id=facility_id, settings=settings)
    finally:
        conn.close()


@router.post("/procurement", response_model=ProcurementOrderOut)
def post_create_procurement_order(
    req: CreateProcurementOrderRequest,
    _actor: str = Depends(require_operator),
    settings: Settings = Depends(get_settings),
) -> ProcurementOrderOut:
    """Create a draft procurement order."""
    conn = get_connection(settings.db_path)
    try:
        return create_procurement_order(conn, req)
    finally:
        conn.close()


@router.post("/procurement/{po_id}/status", response_model=ProcurementOrderOut)
def post_procurement_status(
    po_id: str,
    req: ProcurementStatusRequest,
    actor: str = Depends(require_operator),
    settings: Settings = Depends(get_settings),
) -> ProcurementOrderOut:
    """Transition a procurement order status."""
    conn = get_connection(settings.db_path)
    try:
        return transition_procurement_status(conn, po_id, req, actor=actor)
    finally:
        conn.close()
