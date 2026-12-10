import type {
  AIResponse,
  CustodyEvent,
  ExpirySummaryResponse,
  FacilitySummary,
  HealthResponse,
  InventoryBatch,
  InventoryMovement,
  ProcurementListResponse,
  ProcurementOrder,
  QuarantinedInventory,
  QuarantineEvent,
  RedistributionListResponse,
  RedistributionOrder,
  StockoutForecastItem,
} from "./types";

const BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: {
    method?: "GET" | "POST";
    apiKey?: string | null;
    idempotencyKey?: string;
    body?: unknown;
  } = {}
): Promise<T> {
  const headers: Record<string, string> = {};
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (options.apiKey) {
    headers["X-API-Key"] = options.apiKey;
  }
  if (options.idempotencyKey) {
    headers["Idempotency-Key"] = options.idempotencyKey;
  }

  const res = await fetch(`${BASE}${path}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errJson = await res.json();
      if (errJson?.detail) {
        detail = typeof errJson.detail === "string" ? errJson.detail : JSON.stringify(errJson.detail);
      }
    } catch {
      // ignore parse error
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>("/health"),
  whoami: (apiKey: string) => request<{ actor: string; persistence_mode: string }>("/auth/whoami", { apiKey }),
  demoCredentials: () =>
    request<{ operator_api_key: string; actor: string; persistence_mode: string }>("/auth/demo-credentials"),
  resetDemo: (apiKey: string) => request<{ status: string }>("/demo/reset", { method: "POST", apiKey }),

  facilities: () => request<FacilitySummary[]>("/facilities"),
  inventory: (facilityId?: string) =>
    request<InventoryBatch[]>(`/inventory${facilityId ? `?facility_id=${encodeURIComponent(facilityId)}` : ""}`),
  movements: (facilityId?: string) =>
    request<InventoryMovement[]>(`/inventory/movements${facilityId ? `?facility_id=${encodeURIComponent(facilityId)}` : ""}`),
  adjustInventory: (
    apiKey: string,
    payload: { batch_id: string; movement_type: "receipt" | "consumption" | "adjustment"; quantity_delta: number; reason: string }
  ) =>
    request<InventoryMovement>("/inventory/adjust", {
      method: "POST",
      apiKey,
      idempotencyKey: crypto.randomUUID(),
      body: payload,
    }),

  quarantine: (facilityId?: string) =>
    request<QuarantinedInventory[]>(`/inventory/quarantine${facilityId ? `?facility_id=${encodeURIComponent(facilityId)}` : ""}`),
  quarantineEvents: (quarantineId: string) =>
    request<QuarantineEvent[]>(`/inventory/quarantine/${encodeURIComponent(quarantineId)}/events`),
  resolveQuarantine: (
    apiKey: string,
    quarantineId: string,
    payload: { action: "reinspect" | "release" | "dispose"; resolution_note: string; disposal_method?: string }
  ) =>
    request<QuarantinedInventory>(`/inventory/quarantine/${encodeURIComponent(quarantineId)}/resolve`, {
      method: "POST",
      apiKey,
      idempotencyKey: crypto.randomUUID(),
      body: payload,
    }),

  stockouts: (facilityId?: string) =>
    request<StockoutForecastItem[]>(`/intelligence/stockouts${facilityId ? `?facility_id=${encodeURIComponent(facilityId)}` : ""}`),
  expiry: (facilityId?: string) =>
    request<ExpirySummaryResponse>(`/intelligence/expiry${facilityId ? `?facility_id=${encodeURIComponent(facilityId)}` : ""}`),
  redistribution: (facilityId?: string) =>
    request<RedistributionListResponse>(`/intelligence/redistribution${facilityId ? `?facility_id=${encodeURIComponent(facilityId)}` : ""}`),

  proposeAutoTransfer: (
    apiKey: string,
    payload: { source_facility_id: string; target_facility_id: string; medicine_id: string; source_batch_id: string; quantity: number }
  ) =>
    request<RedistributionOrder>("/intelligence/redistribution/propose", {
      method: "POST",
      apiKey,
      body: payload,
    }),
  proposeManualTransfer: (
    apiKey: string,
    payload: {
      source_facility_id: string;
      target_facility_id: string;
      medicine_id: string;
      source_batch_id: string;
      quantity: number;
      donor_min_protected_qty: number;
      override_reason: string;
      excess_evidence_note: string;
    }
  ) =>
    request<{ deduplicated: boolean; order: RedistributionOrder }>("/intelligence/redistribution/manual", {
      method: "POST",
      apiKey,
      idempotencyKey: crypto.randomUUID(),
      body: payload,
    }),
  transitionTransfer: (
    apiKey: string,
    orderId: string,
    payload: Record<string, unknown>
  ) =>
    request<RedistributionOrder>(`/intelligence/redistribution/${encodeURIComponent(orderId)}/status`, {
      method: "POST",
      apiKey,
      idempotencyKey: crypto.randomUUID(),
      body: payload,
    }),
  custodyEvents: (orderId: string) =>
    request<CustodyEvent[]>(`/intelligence/redistribution/${encodeURIComponent(orderId)}/custody`),

  procurement: (facilityId?: string) =>
    request<ProcurementListResponse>(`/intelligence/procurement${facilityId ? `?facility_id=${encodeURIComponent(facilityId)}` : ""}`),
  createProcurementOrder: (
    apiKey: string,
    payload: { facility_id: string; medicine_id: string; recommended_qty: number; urgency: "critical" | "high" | "normal" }
  ) =>
    request<ProcurementOrder>("/intelligence/procurement", {
      method: "POST",
      apiKey,
      body: payload,
    }),
  transitionProcurement: (apiKey: string, poId: string, targetStatus: string) =>
    request<ProcurementOrder>(`/intelligence/procurement/${encodeURIComponent(poId)}/status`, {
      method: "POST",
      apiKey,
      body: { target_status: targetStatus },
    }),

  aiExplain: (payload: { module: "stockouts" | "expiry" | "redistribution" | "procurement"; facility_id?: string; user_question?: string }) =>
    request<AIResponse>("/ai/explain", { method: "POST", body: payload }),
  aiExecutiveBrief: (payload: { facility_id?: string; user_question?: string }) =>
    request<AIResponse>("/ai/executive-brief", { method: "POST", body: payload }),
};
