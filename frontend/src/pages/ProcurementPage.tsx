import { useState } from "react";
import { api } from "../api/client";
import type { CurrencyMode, ProcurementListResponse } from "../api/types";
import { AIExplainerPanel } from "../components/AIExplainerDrawer";
import { StatusBadge } from "../components/Badges";
import { useAuth } from "../context/AuthContext";
import { formatCurrency } from "../utils/format";

interface Props {
  procurement: ProcurementListResponse | null;
  currency: CurrencyMode;
  selectedFacilityId: string;
  onRefresh: () => Promise<void>;
}

export function ProcurementPage({ procurement, currency, selectedFacilityId, onRefresh }: Props) {
  const { apiKey } = useAuth();
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  const handleCreatePO = async (r: ProcurementListResponse["recommendations"][number]) => {
    if (!apiKey) {
      setFeedback({ type: "err", msg: "Sign in with an Operator Key in the header to create POs." });
      return;
    }
    try {
      const po = await api.createProcurementOrder(apiKey, {
        facility_id: r.facility_id,
        medicine_id: r.medicine_id,
        recommended_qty: r.recommended_qty,
        urgency: r.urgency,
      });
      setFeedback({ type: "ok", msg: `Draft PO ${po.id} created for ${po.recommended_qty} units.` });
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Failed to create PO" });
    }
  };

  const handlePOTransition = async (poId: string, target: string) => {
    if (!apiKey) {
      setFeedback({ type: "err", msg: "Sign in with an Operator Key to update PO status." });
      return;
    }
    try {
      const po = await api.transitionProcurement(apiKey, poId, target);
      setFeedback({ type: "ok", msg: `PO ${po.id} transitioned to ${po.status}.` });
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Failed to update PO" });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy">Intelligent Procurement Planning</h1>
        <p className="text-sm text-slate">
          Double-count-free NetPosition = Usable On-Hand + Committed Inbound + Open POs − Projected Expiry Waste.
        </p>
      </div>

      {feedback && (
        <div
          className={`rounded-xl px-4 py-2.5 text-xs font-medium ${
            feedback.type === "ok" ? "bg-lilac text-navy border border-lavender" : "bg-coral/30 text-navy border border-coral"
          }`}
        >
          {feedback.msg}
        </div>
      )}

      <div className="overflow-x-auto rounded-2xl border border-slate/20 bg-ivory shadow-sm">
        <table className="w-full text-left text-xs">
          <thead className="bg-navy text-ivory">
            <tr>
              <th className="px-4 py-3">Facility & Medicine</th>
              <th className="px-4 py-3">Usable</th>
              <th className="px-4 py-3">Inbound</th>
              <th className="px-4 py-3">Open PO</th>
              <th className="px-4 py-3">Waste</th>
              <th className="px-4 py-3">Net Pos / ROP</th>
              <th className="px-4 py-3">Rec. Qty & Cost</th>
              <th className="px-4 py-3">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate/15">
            {(procurement?.recommendations ?? []).map((r) => (
              <tr key={`${r.facility_id}-${r.medicine_id}`} className="hover:bg-lilac/30">
                <td className="px-4 py-2.5">
                  <p className="font-semibold text-navy">{r.medicine_name}</p>
                  <p className="text-slate">{r.facility_name}</p>
                </td>
                <td className="px-4 py-2.5">{r.usable_on_hand}</td>
                <td className="px-4 py-2.5">{r.committed_inbound_transfers}</td>
                <td className="px-4 py-2.5">{r.open_po_qty}</td>
                <td className="px-4 py-2.5">{r.projected_expiry_waste}</td>
                <td className="px-4 py-2.5 font-semibold text-navy">
                  {r.net_position} / {r.reorder_point ?? "—"}
                </td>
                <td className="px-4 py-2.5 font-semibold">
                  {r.manual_review_required ? (
                    <span className="rounded bg-lilac px-2 py-0.5 text-[11px]">Manual Review</span>
                  ) : (
                    `${r.recommended_qty} (${formatCurrency(r.estimated_cost_usd, currency)})`
                  )}
                </td>
                <td className="px-4 py-2.5">
                  {r.recommended_qty > 0 && (
                    <button
                      type="button"
                      onClick={() => handleCreatePO(r)}
                      className="rounded bg-navy px-2.5 py-1 text-[11px] font-medium text-ivory hover:opacity-90"
                    >
                      Draft PO
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Persisted POs */}
      <div className="overflow-x-auto rounded-2xl border border-slate/20 bg-ivory shadow-sm">
        <div className="border-b border-slate/15 px-4 py-3">
          <h2 className="text-sm font-semibold text-navy">Purchase Orders</h2>
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-lilac text-navy">
            <tr>
              <th className="px-4 py-2.5">PO ID</th>
              <th className="px-4 py-2.5">Facility & Medicine</th>
              <th className="px-4 py-2.5">Qty</th>
              <th className="px-4 py-2.5">Cost</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate/15">
            {(procurement?.orders ?? []).map((po) => (
              <tr key={po.id}>
                <td className="px-4 py-2.5 font-medium text-navy">{po.id}</td>
                <td className="px-4 py-2.5">
                  {po.medicine_name} • <span className="text-slate">{po.facility_name}</span>
                </td>
                <td className="px-4 py-2.5 font-semibold">{po.recommended_qty}</td>
                <td className="px-4 py-2.5">{formatCurrency(po.estimated_cost_usd, currency)}</td>
                <td className="px-4 py-2.5">
                  <StatusBadge status={po.status} />
                </td>
                <td className="px-4 py-2.5 flex gap-1.5">
                  {po.status === "draft" && (
                    <button
                      type="button"
                      onClick={() => handlePOTransition(po.id, "approved")}
                      className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                    >
                      Approve
                    </button>
                  )}
                  {po.status === "approved" && (
                    <button
                      type="button"
                      onClick={() => handlePOTransition(po.id, "ordered")}
                      className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                    >
                      Mark Ordered
                    </button>
                  )}
                  {po.status === "ordered" && (
                    <button
                      type="button"
                      onClick={() => handlePOTransition(po.id, "received")}
                      className="rounded bg-lavender px-2 py-1 text-[11px] font-semibold text-navy"
                    >
                      Receive Stock
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <AIExplainerPanel module="procurement" facilityId={selectedFacilityId} />
    </div>
  );
}
