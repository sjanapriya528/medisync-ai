export type PersistenceMode = "ephemeral_seeded_demo" | "production";
export type CurrencyMode = "USD" | "INR";

export interface HealthResponse {
  status: "ok";
  app_name: string;
  app_version: string;
  persistence_mode: PersistenceMode;
  gemini_configured: boolean;
  facilities_count: number;
  batches_count: number;
}

export interface FacilitySummary {
  id: string;
  name: string;
  facility_type: "hospital" | "clinic" | "depot";
  region: string;
  latitude: number;
  longitude: number;
  has_cold_chain: boolean;
  lead_time_days: number;
  total_skus: number;
  usable_units: number;
  critical_stockouts: number;
  expiring_30d_units: number;
  quarantined_units: number;
}

export interface InventoryBatch {
  id: string;
  facility_id: string;
  facility_name: string;
  medicine_id: string;
  medicine_name: string;
  unit: string;
  criticality: "V" | "E" | "N";
  requires_cold_chain: boolean;
  lot_number: string;
  quantity_on_hand: number;
  reserved_quantity: number;
  available_quantity: number;
  received_date: string;
  expiry_date: string;
  days_to_expiry: number;
  is_expired: boolean;
  origin_batch_id: string | null;
  updated_at: string;
}

export interface InventoryMovement {
  id: string;
  facility_id: string;
  medicine_id: string;
  batch_id: string;
  movement_type: string;
  quantity_delta: number;
  balance_after: number;
  reference_id: string | null;
  reason: string;
  actor: string;
  created_at: string;
}

export interface DailyDemandPoint {
  date: string;
  observed_units: number | null;
  ewma_baseline: number | null;
  is_spike: boolean;
}

export interface StockoutForecastItem {
  facility_id: string;
  facility_name: string;
  medicine_id: string;
  medicine_name: string;
  criticality: "V" | "E" | "N";
  unit: string;
  lead_time_days: number;
  usable_stock: number;
  reserved_stock: number;
  predicted_daily_demand: number | null;
  demand_std_dev: number | null;
  safety_stock: number | null;
  reorder_point: number | null;
  doi_days: number | null;
  projected_stockout_date: string | null;
  risk_level: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "NO_DATA";
  data_status: "no_data" | "insufficient_data" | "sufficient";
  demand_regime: string;
  forecast_confidence: "none" | "low" | "medium" | "high";
  forecast_method: string;
  observed_days: number;
  missing_days: number;
  zero_consumption_days: number;
  data_completeness_ratio: number;
  spike_detected: boolean;
  raw_peak_demand: number | null;
  spike_dates: string[];
  history_series: DailyDemandPoint[];
}

export interface ExpiryBatchRisk {
  batch_id: string;
  facility_id: string;
  facility_name: string;
  medicine_id: string;
  medicine_name: string;
  lot_number: string;
  expiry_date: string;
  days_to_expiry: number;
  expiry_bucket: "expired" | "0-30d" | "31-60d" | "61-90d" | ">90d";
  quantity_on_hand: number;
  reserved_quantity: number;
  available_quantity: number;
  projected_waste_units: number;
  value_at_risk_usd: number;
  manual_review_required: boolean;
  data_status: string;
}

export interface ExpirySummaryResponse {
  total_value_at_risk_usd: number;
  total_projected_waste_units: number;
  bucket_totals: Record<string, number>;
  items: ExpiryBatchRisk[];
}

export interface RedistributionProposalPreview {
  source_facility_id: string;
  source_facility_name: string;
  target_facility_id: string;
  target_facility_name: string;
  medicine_id: string;
  medicine_name: string;
  source_batch_id: string;
  lot_number: string;
  expiry_date: string;
  recommended_qty: number;
  donor_aggregate_usable: number;
  donor_min_required: number;
  recipient_need: number;
  distance_km: number;
  estimated_transit_days: number;
  usable_days_at_recipient: number;
  estimated_savings_usd: number;
  rationale: string;
}

export interface RedistributionOrder {
  id: string;
  source_facility_id: string;
  source_facility_name: string;
  target_facility_id: string;
  target_facility_name: string;
  medicine_id: string;
  medicine_name: string;
  source_batch_id: string;
  destination_batch_id: string | null;
  lot_number: string;
  expiry_date: string;
  quantity: number;
  distance_km: number;
  estimated_transit_days: number;
  estimated_savings_usd: number;
  is_manual_override: boolean;
  donor_min_protected_qty: number | null;
  override_reason: string | null;
  excess_evidence_note: string | null;
  proposed_by: string;
  approved_by: string | null;
  status: string;
  physical_location: string;
  inspection_passed: boolean | null;
  inspection_note: string | null;
  created_at: string;
  updated_at: string;
}

export interface RedistributionListResponse {
  auto_proposals: RedistributionProposalPreview[];
  orders: RedistributionOrder[];
}

export interface CustodyEvent {
  id: string;
  transfer_id: string;
  batch_id: string;
  medicine_id: string;
  quantity: number;
  custody_state: string;
  physical_location: string;
  responsible_custodian: string;
  event_notes: string;
  actor: string;
  event_timestamp: string;
}

export interface QuarantinedInventory {
  id: string;
  facility_id: string;
  facility_name: string;
  medicine_id: string;
  medicine_name: string;
  batch_id: string;
  lot_number: string;
  expiry_date: string;
  quantity: number;
  quarantine_location: string;
  reason: string;
  source_transfer_id: string | null;
  status: "quarantined" | "released" | "disposed";
  resolution_note: string | null;
  disposal_method: string | null;
  resolved_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface QuarantineEvent {
  id: string;
  quarantine_id: string;
  event_type: "created" | "reinspected" | "released" | "disposed";
  quantity: number;
  reason: string;
  actor: string;
  event_timestamp: string;
}

export interface ProcurementRecommendation {
  facility_id: string;
  facility_name: string;
  medicine_id: string;
  medicine_name: string;
  criticality: "V" | "E" | "N";
  usable_on_hand: number;
  reserved_on_hand: number;
  committed_inbound_transfers: number;
  open_po_qty: number;
  projected_expiry_waste: number;
  net_position: number;
  reorder_point: number | null;
  recommended_qty: number;
  estimated_cost_usd: number;
  urgency: "critical" | "high" | "normal";
  manual_review_required: boolean;
  data_status: string;
}

export interface ProcurementOrder {
  id: string;
  facility_id: string;
  facility_name: string;
  medicine_id: string;
  medicine_name: string;
  recommended_qty: number;
  estimated_cost_usd: number;
  urgency: "critical" | "high" | "normal";
  status: string;
  created_at: string;
  updated_at: string;
}

export interface ProcurementListResponse {
  recommendations: ProcurementRecommendation[];
  orders: ProcurementOrder[];
}

export interface AIResponse {
  source: "gemini" | "deterministic_fallback";
  model: string;
  summary: string;
  key_findings: string[];
  recommended_actions: string[];
  grounded_metrics: Record<string, unknown>;
}
