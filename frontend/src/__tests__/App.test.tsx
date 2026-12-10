import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

function createApiMock(options: { failHealth?: boolean } = {}) {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";

    if (options.failHealth && url.endsWith("/health")) {
      return new Response(JSON.stringify({ detail: "Backend unavailable" }), { status: 503 });
    }
    if (url.endsWith("/health")) {
      return new Response(
        JSON.stringify({
          status: "ok",
          app_name: "MediSync AI",
          app_version: "1.0.0",
          persistence_mode: "ephemeral_seeded_demo",
          gemini_configured: false,
          facilities_count: 4,
          batches_count: 21,
        }),
        { status: 200 }
      );
    }
    if (url.endsWith("/auth/demo-credentials")) {
      return new Response(
        JSON.stringify({
          operator_api_key: "demo-key-123",
          actor: "ops-coordinator",
          persistence_mode: "ephemeral_seeded_demo",
        }),
        { status: 200 }
      );
    }
    if (url.endsWith("/auth/whoami")) {
      return new Response(
        JSON.stringify({ actor: "ops-coordinator", persistence_mode: "ephemeral_seeded_demo" }),
        { status: 200 }
      );
    }
    if (url.endsWith("/demo/reset") && method === "POST") {
      return new Response(JSON.stringify({ status: "ok" }), { status: 200 });
    }
    if (url.includes("/facilities")) {
      return new Response(
        JSON.stringify([
          {
            id: "FAC-001",
            name: "Central General Hospital",
            facility_type: "hospital",
            region: "Central Metro",
            latitude: 37.77,
            longitude: -122.41,
            has_cold_chain: true,
            lead_time_days: 4,
            total_skus: 6,
            usable_units: 7000,
            critical_stockouts: 2,
            expiring_30d_units: 0,
            quarantined_units: 12,
          },
        ]),
        { status: 200 }
      );
    }
    if (url.includes("/inventory/quarantine/") && url.endsWith("/resolve") && method === "POST") {
      return new Response(
        JSON.stringify({
          id: "QUAR-SEED-001",
          facility_id: "FAC-001",
          facility_name: "Central General Hospital",
          medicine_id: "MED-002",
          medicine_name: "Human Insulin Regular",
          batch_id: "BAT-2001",
          lot_number: "LOT-INS-201Q",
          expiry_date: "2027-02-01",
          quantity: 12,
          quarantine_location: "Cage B",
          reason: "Temp alert",
          source_transfer_id: null,
          status: "released",
          resolution_note: "QA passed",
          disposal_method: null,
          resolved_by: "ops-coordinator",
          created_at: "2026-12-09T00:00:00Z",
          updated_at: "2026-12-09T01:00:00Z",
        }),
        { status: 200 }
      );
    }
    if (url.includes("/inventory/quarantine")) {
      return new Response(
        JSON.stringify([
          {
            id: "QUAR-SEED-001",
            facility_id: "FAC-001",
            facility_name: "Central General Hospital",
            medicine_id: "MED-002",
            medicine_name: "Human Insulin Regular",
            batch_id: "BAT-2001",
            lot_number: "LOT-INS-201Q",
            expiry_date: "2027-02-01",
            quantity: 12,
            quarantine_location: "Cage B",
            reason: "Temp alert",
            source_transfer_id: null,
            status: "quarantined",
            resolution_note: null,
            disposal_method: null,
            resolved_by: null,
            created_at: "2026-12-09T00:00:00Z",
            updated_at: "2026-12-09T00:00:00Z",
          },
        ]),
        { status: 200 }
      );
    }
    if (url.includes("/inventory/movements")) {
      return new Response(JSON.stringify([]), { status: 200 });
    }
    if (url.includes("/inventory")) {
      return new Response(JSON.stringify([]), { status: 200 });
    }
    if (url.includes("/intelligence/stockouts")) {
      return new Response(
        JSON.stringify([
          {
            facility_id: "FAC-001",
            facility_name: "Central General Hospital",
            medicine_id: "MED-001",
            medicine_name: "Ceftriaxone 1g Injection",
            criticality: "V",
            unit: "vial",
            lead_time_days: 4,
            usable_stock: 72,
            reserved_stock: 0,
            predicted_daily_demand: 20,
            demand_std_dev: 2.1,
            safety_stock: 10,
            reorder_point: 90,
            doi_days: 3.6,
            projected_stockout_date: "2026-12-12",
            risk_level: "CRITICAL",
            data_status: "sufficient",
            demand_regime: "stable",
            forecast_confidence: "high",
            forecast_method: "ewma_observed",
            observed_days: 60,
            missing_days: 0,
            zero_consumption_days: 0,
            data_completeness_ratio: 1.0,
            spike_detected: false,
            raw_peak_demand: 24,
            spike_dates: [],
            history_series: [],
          },
        ]),
        { status: 200 }
      );
    }
    if (url.includes("/intelligence/expiry")) {
      return new Response(
        JSON.stringify({
          total_value_at_risk_usd: 1250.5,
          total_projected_waste_units: 50,
          bucket_totals: { expired: 0, "0-30d": 50, "31-60d": 0, "61-90d": 0, ">90d": 100 },
          items: [],
        }),
        { status: 200 }
      );
    }
    if (url.includes("/intelligence/redistribution/") && url.endsWith("/status") && method === "POST") {
      return new Response(
        JSON.stringify({
          id: "ORD-100",
          source_facility_id: "FAC-003",
          source_facility_name: "East Valley Regional Depot",
          target_facility_id: "FAC-001",
          target_facility_name: "Central General Hospital",
          medicine_id: "MED-001",
          medicine_name: "Ceftriaxone 1g Injection",
          source_batch_id: "BAT-1004",
          destination_batch_id: null,
          lot_number: "LOT-CEF-103B",
          expiry_date: "2027-06-01",
          quantity: 50,
          distance_km: 58.2,
          estimated_transit_days: 0.65,
          estimated_savings_usd: 425,
          is_manual_override: false,
          donor_min_protected_qty: null,
          override_reason: null,
          excess_evidence_note: null,
          proposed_by: "ops-coordinator",
          approved_by: "ops-coordinator",
          status: "approved",
          physical_location: "donor_facility",
          inspection_passed: null,
          inspection_note: null,
          created_at: "2026-12-09T00:00:00Z",
          updated_at: "2026-12-09T01:00:00Z",
        }),
        { status: 200 }
      );
    }
    if (url.includes("/intelligence/redistribution")) {
      return new Response(
        JSON.stringify({
          auto_proposals: [],
          orders: [
            {
              id: "ORD-100",
              source_facility_id: "FAC-003",
              source_facility_name: "East Valley Regional Depot",
              target_facility_id: "FAC-001",
              target_facility_name: "Central General Hospital",
              medicine_id: "MED-001",
              medicine_name: "Ceftriaxone 1g Injection",
              source_batch_id: "BAT-1004",
              destination_batch_id: null,
              lot_number: "LOT-CEF-103B",
              expiry_date: "2027-06-01",
              quantity: 50,
              distance_km: 58.2,
              estimated_transit_days: 0.65,
              estimated_savings_usd: 425,
              is_manual_override: false,
              donor_min_protected_qty: null,
              override_reason: null,
              excess_evidence_note: null,
              proposed_by: "ops-coordinator",
              approved_by: null,
              status: "proposed",
              physical_location: "donor_facility",
              inspection_passed: null,
              inspection_note: null,
              created_at: "2026-12-09T00:00:00Z",
              updated_at: "2026-12-09T00:00:00Z",
            },
          ],
        }),
        { status: 200 }
      );
    }
    if (url.includes("/intelligence/procurement")) {
      return new Response(JSON.stringify({ recommendations: [], orders: [] }), { status: 200 });
    }
    if (url.includes("/ai/explain") || url.includes("/ai/executive-brief")) {
      return new Response(
        JSON.stringify({
          source: "deterministic_fallback",
          model: "deterministic-template",
          summary: "Grounded summary from computed metrics.",
          key_findings: ["72 usable units at Central General Hospital."],
          recommended_actions: ["Approve safe redistribution."],
          grounded_metrics: {},
        }),
        { status: 200 }
      );
    }
    return new Response(JSON.stringify([]), { status: 200 });
  });
}

describe("MediSync AI App", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders error banner cleanly when backend fails", async () => {
    vi.stubGlobal("fetch", createApiMock({ failHealth: true }));
    render(<App />);
    await waitFor(() => {
      expect(screen.getByText("Backend unavailable")).toBeInTheDocument();
    });
  });

  it("navigates across all views, signs in/out, approves transfer, resolves quarantine, resets demo, and queries AI", async () => {
    const fetchMock = createApiMock();
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Network Supply Overview")).toBeInTheDocument();
    });
    expect(screen.getByText("$1,250.50")).toBeInTheDocument();

    // Sign in as Demo Coordinator (in-memory X-API-Key)
    fireEvent.click(screen.getByText("Operator Sign-In"));
    fireEvent.click(screen.getByText("Sign in as Demo Coordinator"));
    await waitFor(() => {
      expect(screen.getByText("Operator: ops-coordinator")).toBeInTheDocument();
    });

    // Navigate through all views
    fireEvent.click(screen.getByText("Facilities & Stock"));
    expect(screen.getByText("Facilities & Batch Inventory")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Stockout Intelligence"));
    expect(screen.getByText("Predictive Stockout Intelligence")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Expiry Intelligence"));
    expect(screen.getByText("Medicine Expiry Intelligence (FEFO)")).toBeInTheDocument();

    // Redistribution approval workflow
    fireEvent.click(screen.getByText("Smart Redistribution"));
    expect(screen.getByText("Smart Resource Redistribution")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Approve"));
    await waitFor(() => {
      expect(screen.getByText(/Order ORD-100 transitioned to approved/)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Procurement"));
    expect(screen.getByText("Intelligent Procurement Planning")).toBeInTheDocument();

    // Quarantine resolution workflow
    fireEvent.click(screen.getByText("Quarantine & Audit"));
    expect(screen.getByText("Quarantine & Append-Only Audit Log")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Resolve"));
    fireEvent.change(screen.getByPlaceholderText("Resolution / inspection note"), {
      target: { value: "QA passed" },
    });
    fireEvent.click(screen.getByText("Submit"));
    await waitFor(() => {
      expect(screen.getByText(/Quarantine QUAR-SEED-001 updated/)).toBeInTheDocument();
    });

    // AI Decision Brief "Ask Why"
    fireEvent.click(screen.getByText("AI Decision Brief"));
    expect(screen.getByText("AI Decision Intelligence")).toBeInTheDocument();
    fireEvent.click(screen.getAllByText("Generate Grounded Brief")[0]);
    await waitFor(() => {
      expect(screen.getByText("Grounded summary from computed metrics.")).toBeInTheDocument();
    });

    // Reset Demo & Sign Out
    fireEvent.click(screen.getByText("Reset Demo"));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/demo/reset",
        expect.objectContaining({ method: "POST" })
      );
    });

    fireEvent.click(screen.getByText("Sign Out"));
    expect(screen.getByText("Operator Sign-In")).toBeInTheDocument();
  });
});
