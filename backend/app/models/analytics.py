"""Analytics, forecasting, expiry, redistribution, and procurement DTOs."""

from typing import Literal
from pydantic import BaseModel, Field, model_validator

from app.models.inventory import PhysicalLocation


ForecastConfidence = Literal["none", "low", "medium", "high"]
DataStatus = Literal["no_data", "insufficient_data", "sufficient"]
RiskLevel = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "NO_DATA"]
TransferStatus = Literal[
    "proposed",
    "approved",
    "in_transit",
    "completed",
    "rejected",
    "cancelled",
    "failed_delivery",
    "return_in_transit",
    "returned_to_origin",
]
ProcurementStatus = Literal["draft", "approved", "ordered", "received", "cancelled"]


class DailyDemandPoint(BaseModel):
    date: str
    observed_units: int | None
    ewma_baseline: float | None
    is_spike: bool = False


class StockoutForecastItem(BaseModel):
    facility_id: str
    facility_name: str
    medicine_id: str
    medicine_name: str
    criticality: Literal["V", "E", "N"]
    unit: str
    lead_time_days: int
    usable_stock: int
    reserved_stock: int
    predicted_daily_demand: float | None
    demand_std_dev: float | None
    safety_stock: int | None
    reorder_point: int | None
    doi_days: float | None
    projected_stockout_date: str | None
    risk_level: RiskLevel
    data_status: DataStatus
    demand_regime: str
    forecast_confidence: ForecastConfidence
    forecast_method: str
    observed_days: int
    missing_days: int
    zero_consumption_days: int
    data_completeness_ratio: float
    spike_detected: bool
    raw_peak_demand: int | None
    spike_dates: list[str]
    history_series: list[DailyDemandPoint] = []


class ExpiryBatchRisk(BaseModel):
    batch_id: str
    facility_id: str
    facility_name: str
    medicine_id: str
    medicine_name: str
    lot_number: str
    expiry_date: str
    days_to_expiry: int
    expiry_bucket: Literal["expired", "0-30d", "31-60d", "61-90d", ">90d"]
    quantity_on_hand: int
    reserved_quantity: int
    available_quantity: int
    projected_waste_units: int
    value_at_risk_usd: float
    manual_review_required: bool
    data_status: DataStatus


class ExpirySummaryResponse(BaseModel):
    total_value_at_risk_usd: float
    total_projected_waste_units: int
    bucket_totals: dict[str, int]
    items: list[ExpiryBatchRisk]


class RedistributionOrderOut(BaseModel):
    id: str
    source_facility_id: str
    source_facility_name: str
    target_facility_id: str
    target_facility_name: str
    medicine_id: str
    medicine_name: str
    source_batch_id: str
    destination_batch_id: str | None
    lot_number: str
    expiry_date: str
    quantity: int
    distance_km: float
    estimated_transit_days: float
    estimated_savings_usd: float
    is_manual_override: bool
    donor_min_protected_qty: int | None
    override_reason: str | None
    excess_evidence_note: str | None
    proposed_by: str
    approved_by: str | None
    status: TransferStatus
    physical_location: PhysicalLocation
    inspection_passed: bool | None
    inspection_note: str | None
    created_at: str
    updated_at: str


class RedistributionProposalPreview(BaseModel):
    source_facility_id: str
    source_facility_name: str
    target_facility_id: str
    target_facility_name: str
    medicine_id: str
    medicine_name: str
    source_batch_id: str
    lot_number: str
    expiry_date: str
    recommended_qty: int
    donor_aggregate_usable: int
    donor_min_required: int
    recipient_need: int
    distance_km: float
    estimated_transit_days: float
    usable_days_at_recipient: float
    estimated_savings_usd: float
    rationale: str


class RedistributionListResponse(BaseModel):
    auto_proposals: list[RedistributionProposalPreview]
    orders: list[RedistributionOrderOut]


class ManualRedistributionRequest(BaseModel):
    source_facility_id: str = Field(min_length=1, max_length=64)
    target_facility_id: str = Field(min_length=1, max_length=64)
    medicine_id: str = Field(min_length=1, max_length=64)
    source_batch_id: str = Field(min_length=1, max_length=64)
    quantity: int = Field(gt=0, le=1_000_000)
    donor_min_protected_qty: int = Field(ge=0, le=1_000_000)
    override_reason: str = Field(min_length=5, max_length=500)
    excess_evidence_note: str = Field(min_length=5, max_length=500)


class TransferStatusTransitionRequest(BaseModel):
    target_status: TransferStatus
    reason: str | None = Field(default=None, max_length=500)
    physical_location_note: str | None = Field(default=None, max_length=300)
    responsible_custodian: str | None = Field(default=None, max_length=200)
    inspection_passed: bool | None = None
    inspection_note: str | None = Field(default=None, max_length=500)
    quarantine_location: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def validate_required_fields(self) -> "TransferStatusTransitionRequest":
        if self.target_status in ("rejected", "cancelled", "failed_delivery"):
            if not self.reason or not self.reason.strip():
                raise ValueError(f"reason is required when transitioning to '{self.target_status}'")
        if self.target_status in ("in_transit", "failed_delivery", "return_in_transit"):
            if not self.physical_location_note or not self.physical_location_note.strip():
                raise ValueError(f"physical_location_note is required for '{self.target_status}'")
            if not self.responsible_custodian or not self.responsible_custodian.strip():
                raise ValueError(f"responsible_custodian is required for '{self.target_status}'")
        if self.target_status == "returned_to_origin":
            if self.inspection_passed is None:
                raise ValueError("inspection_passed is required for 'returned_to_origin'")
            if not self.inspection_note or not self.inspection_note.strip():
                raise ValueError("inspection_note is required for 'returned_to_origin'")
            if self.inspection_passed is False and (not self.quarantine_location or not self.quarantine_location.strip()):
                raise ValueError("quarantine_location is required when inspection_passed is False")
        return self


class ProcurementRecommendation(BaseModel):
    facility_id: str
    facility_name: str
    medicine_id: str
    medicine_name: str
    criticality: Literal["V", "E", "N"]
    usable_on_hand: int
    reserved_on_hand: int
    committed_inbound_transfers: int
    open_po_qty: int
    projected_expiry_waste: int
    net_position: int
    reorder_point: int | None
    recommended_qty: int
    estimated_cost_usd: float
    urgency: Literal["critical", "high", "normal"]
    manual_review_required: bool
    data_status: DataStatus


class ProcurementOrderOut(BaseModel):
    id: str
    facility_id: str
    facility_name: str
    medicine_id: str
    medicine_name: str
    recommended_qty: int
    estimated_cost_usd: float
    urgency: Literal["critical", "high", "normal"]
    status: ProcurementStatus
    created_at: str
    updated_at: str


class ProcurementListResponse(BaseModel):
    recommendations: list[ProcurementRecommendation]
    orders: list[ProcurementOrderOut]


class ProcurementStatusRequest(BaseModel):
    target_status: ProcurementStatus
    reason: str | None = Field(default=None, max_length=300)


class CreateProcurementOrderRequest(BaseModel):
    facility_id: str = Field(min_length=1, max_length=64)
    medicine_id: str = Field(min_length=1, max_length=64)
    recommended_qty: int = Field(gt=0, le=1_000_000)
    urgency: Literal["critical", "high", "normal"] = "high"
