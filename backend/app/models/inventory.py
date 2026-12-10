"""Inventory, movement ledger, custody, and quarantine Pydantic schemas."""

from typing import Literal
from pydantic import BaseModel, Field, model_validator


MovementType = Literal[
    "receipt",
    "consumption",
    "adjustment",
    "transfer_out",
    "transfer_in",
    "return_receipt",
    "return_quarantine",
    "quarantine_release",
    "quarantine_disposal",
]

CustodyState = Literal[
    "in_transit_outbound",
    "carrier_hold_failed_delivery",
    "in_transit_return",
    "recipient_facility",
    "donor_returned_inspected",
    "donor_quarantine",
]

PhysicalLocation = Literal[
    "donor_facility",
    "in_transit_outbound",
    "recipient_facility",
    "carrier_hold_failed_delivery",
    "in_transit_return",
    "donor_returned_inspected",
    "donor_quarantine",
]

QuarantineStatus = Literal["quarantined", "released", "disposed"]
QuarantineEventType = Literal["created", "reinspected", "released", "disposed"]


class InventoryBatchOut(BaseModel):
    id: str
    facility_id: str
    facility_name: str
    medicine_id: str
    medicine_name: str
    unit: str
    criticality: Literal["V", "E", "N"]
    requires_cold_chain: bool
    lot_number: str
    quantity_on_hand: int
    reserved_quantity: int
    available_quantity: int
    received_date: str
    expiry_date: str
    days_to_expiry: int
    is_expired: bool
    origin_batch_id: str | None = None
    updated_at: str


class InventoryAdjustRequest(BaseModel):
    batch_id: str = Field(min_length=1, max_length=64)
    movement_type: Literal["receipt", "consumption", "adjustment"]
    quantity_delta: int = Field(..., ge=-1_000_000, le=1_000_000, description="Positive for receipt/upward adjustment, negative for consumption/downward adjustment")
    reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def validate_delta_direction(self) -> "InventoryAdjustRequest":
        if self.quantity_delta == 0:
            raise ValueError("quantity_delta must be non-zero")
        if self.movement_type == "receipt" and self.quantity_delta < 0:
            raise ValueError("receipt requires a positive quantity_delta")
        if self.movement_type == "consumption" and self.quantity_delta > 0:
            raise ValueError("consumption requires a negative quantity_delta")
        return self


class InventoryMovementOut(BaseModel):
    id: str
    facility_id: str
    medicine_id: str
    batch_id: str
    movement_type: MovementType
    quantity_delta: int
    balance_after: int
    reference_id: str | None
    reason: str
    actor: str
    created_at: str


class CustodyEventOut(BaseModel):
    id: str
    transfer_id: str
    batch_id: str
    medicine_id: str
    quantity: int
    custody_state: CustodyState
    physical_location: str
    responsible_custodian: str
    event_notes: str
    actor: str
    event_timestamp: str


class QuarantinedInventoryOut(BaseModel):
    id: str
    facility_id: str
    facility_name: str
    medicine_id: str
    medicine_name: str
    batch_id: str
    lot_number: str
    expiry_date: str
    quantity: int
    quarantine_location: str
    reason: str
    source_transfer_id: str | None
    status: QuarantineStatus
    resolution_note: str | None
    disposal_method: str | None
    resolved_by: str | None
    created_at: str
    updated_at: str


class QuarantineEventOut(BaseModel):
    id: str
    quarantine_id: str
    event_type: QuarantineEventType
    quantity: int
    reason: str
    actor: str
    event_timestamp: str


class QuarantineResolveRequest(BaseModel):
    action: Literal["reinspect", "release", "dispose"]
    resolution_note: str = Field(min_length=3, max_length=500)
    disposal_method: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def validate_disposal(self) -> "QuarantineResolveRequest":
        if self.action == "dispose" and (not self.disposal_method or not self.disposal_method.strip()):
            raise ValueError("disposal_method is required when action is 'dispose'")
        return self
