import { useState } from "react";
import { api } from "../api/client";
import type {
  CurrencyMode,
  CustodyEvent,
  FacilitySummary,
  InventoryBatch,
  RedistributionListResponse,
  RedistributionOrder,
} from "../api/types";
import { AIExplainerPanel } from "../components/AIExplainerDrawer";
import { StatusBadge } from "../components/Badges";
import { useAuth } from "../context/AuthContext";
import { formatCurrency } from "../utils/format";

interface Props {
  redistribution: RedistributionListResponse | null;
  facilities: FacilitySummary[];
  batches: InventoryBatch[];
  currency: CurrencyMode;
  selectedFacilityId: string;
  onRefresh: () => Promise<void>;
}

export function RedistributionPage({
  redistribution,
  facilities,
  batches,
  currency,
  selectedFacilityId,
  onRefresh,
}: Props) {
  const { apiKey } = useAuth();
  const [busyId, setBusyId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);
  const [custodyList, setCustodyList] = useState<CustodyEvent[] | null>(null);
  const [custodyOrderId, setCustodyOrderId] = useState<string | null>(null);

  // Action modal state for dispatch / fail / return
  const [actionOrder, setActionOrder] = useState<{ order: RedistributionOrder; target: string } | null>(null);
  const [reason, setReason] = useState("");
  const [locNote, setLocNote] = useState("");
  const [custodian, setCustodian] = useState("");
  const [inspPassed, setInspPassed] = useState(true);
  const [inspNote, setInspNote] = useState("");
  const [quarLoc, setQuarLoc] = useState("");

  // Manual override form
  const [showManual, setShowManual] = useState(false);
  const [mBatchId, setMBatchId] = useState("");
  const [mTargetFac, setMTargetFac] = useState("");
  const [mQty, setMQty] = useState("20");
  const [mFloor, setMFloor] = useState("50");
  const [mReason, setMReason] = useState("");
  const [mEvidence, setMEvidence] = useState("");

  const requireKey = () => {
    if (!apiKey) {
      setFeedback({ type: "err", msg: "Sign in with an Operator Key in the header to execute transfers." });
      return false;
    }
    return true;
  };

  const handleCreateAuto = async (p: RedistributionListResponse["auto_proposals"][number]) => {
    if (!requireKey() || !apiKey) return;
    setBusyId(p.source_batch_id + p.target_facility_id);
    setFeedback(null);
    try {
      const created = await api.proposeAutoTransfer(apiKey, {
        source_facility_id: p.source_facility_id,
        target_facility_id: p.target_facility_id,
        medicine_id: p.medicine_id,
        source_batch_id: p.source_batch_id,
        quantity: p.recommended_qty,
      });
      setFeedback({ type: "ok", msg: `Created proposal ${created.id} (${created.quantity} units).` });
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Failed to create proposal" });
    } finally {
      setBusyId(null);
    }
  };

  const handleQuickTransition = async (order: RedistributionOrder, target: string) => {
    if (!requireKey() || !apiKey) return;
    if (["in_transit", "failed_delivery", "return_in_transit", "returned_to_origin", "cancelled", "rejected"].includes(target)) {
      setActionOrder({ order, target });
      setReason("");
      setLocNote("");
      setCustodian("");
      setInspPassed(true);
      setInspNote("");
      setQuarLoc(`${order.source_facility_id} Quarantine Bay`);
      return;
    }
    setBusyId(order.id);
    setFeedback(null);
    try {
      const updated = await api.transitionTransfer(apiKey, order.id, { target_status: target });
      setFeedback({ type: "ok", msg: `Order ${updated.id} transitioned to ${updated.status}.` });
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Transition failed" });
    } finally {
      setBusyId(null);
    }
  };

  const handleModalSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!apiKey || !actionOrder) return;
    const { order, target } = actionOrder;
    setBusyId(order.id);
    setFeedback(null);
    try {
      const payload: Record<string, unknown> = { target_status: target };
      if (reason.trim()) payload.reason = reason.trim();
      if (locNote.trim()) payload.physical_location_note = locNote.trim();
      if (custodian.trim()) payload.responsible_custodian = custodian.trim();
      if (target === "returned_to_origin") {
        payload.inspection_passed = inspPassed;
        payload.inspection_note = inspNote.trim();
        if (!inspPassed) payload.quarantine_location = quarLoc.trim();
      }
      const updated = await api.transitionTransfer(apiKey, order.id, payload);
      setFeedback({ type: "ok", msg: `Order ${updated.id} -> ${updated.status} (${updated.physical_location}).` });
      setActionOrder(null);
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Transition failed" });
    } finally {
      setBusyId(null);
    }
  };

  const handleManualSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!requireKey() || !apiKey) return;
    const batch = batches.find((b) => b.id === (mBatchId || batches[0]?.id));
    if (!batch) return;
    setBusyId("manual");
    setFeedback(null);
    try {
      const res = await api.proposeManualTransfer(apiKey, {
        source_facility_id: batch.facility_id,
        target_facility_id: mTargetFac || facilities.find((f) => f.id !== batch.facility_id)?.id || "",
        medicine_id: batch.medicine_id,
        source_batch_id: batch.id,
        quantity: parseInt(mQty, 10),
        donor_min_protected_qty: parseInt(mFloor, 10),
        override_reason: mReason.trim(),
        excess_evidence_note: mEvidence.trim(),
      });
      setFeedback({
        type: "ok",
        msg: res.deduplicated
          ? `Deduplicated existing manual proposal ${res.order.id}.`
          : `Created manual proposal ${res.order.id}.`,
      });
      setShowManual(false);
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Manual proposal rejected" });
    } finally {
      setBusyId(null);
    }
  };

  const handleViewCustody = async (orderId: string) => {
    try {
      const events = await api.custodyEvents(orderId);
      setCustodyOrderId(orderId);
      setCustodyList(events);
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Could not load custody events" });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy">Smart Resource Redistribution</h1>
          <p className="text-sm text-slate">
            Aggregate donor safety-floor protection, cold-chain validation, atomic reservations, and off-site custody tracking.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowManual((v) => !v)}
          className="rounded-xl bg-navy px-4 py-2 text-xs font-semibold text-ivory hover:opacity-90"
        >
          {showManual ? "Close Manual Override" : "+ Manual Override Proposal"}
        </button>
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

      {showManual && (
        <form onSubmit={handleManualSubmit} className="rounded-2xl border border-lavender bg-lilac/40 p-5 space-y-3">
          <h2 className="text-sm font-semibold text-navy">Manual Donor Override Proposal (Protected Floor + Evidence Required)</h2>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <select
              value={mBatchId || batches[0]?.id || ""}
              onChange={(e) => setMBatchId(e.target.value)}
              className="rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
            >
              {batches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.id} • {b.facility_name} • {b.medicine_name} ({b.available_quantity})
                </option>
              ))}
            </select>
            <select
              value={mTargetFac || facilities[0]?.id || ""}
              onChange={(e) => setMTargetFac(e.target.value)}
              className="rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
            >
              {facilities.map((f) => (
                <option key={f.id} value={f.id}>
                  To: {f.name}
                </option>
              ))}
            </select>
            <input
              type="number"
              min={1}
              value={mQty}
              onChange={(e) => setMQty(e.target.value)}
              placeholder="Transfer Qty"
              className="rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
            />
            <input
              type="number"
              min={0}
              value={mFloor}
              onChange={(e) => setMFloor(e.target.value)}
              placeholder="Donor Min Protected Qty"
              className="rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
            />
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <input
              type="text"
              required
              minLength={5}
              value={mReason}
              onChange={(e) => setMReason(e.target.value)}
              placeholder="Override reason (min 5 chars)"
              className="rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
            />
            <input
              type="text"
              required
              minLength={5}
              value={mEvidence}
              onChange={(e) => setMEvidence(e.target.value)}
              placeholder="Supporting excess-stock evidence note (min 5 chars)"
              className="rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
            />
          </div>
          <button
            type="submit"
            disabled={busyId === "manual"}
            className="rounded-lg bg-navy px-4 py-2 text-xs font-semibold text-ivory disabled:opacity-50"
          >
            Submit Manual Proposal
          </button>
        </form>
      )}

      {/* Auto Proposals */}
      <div className="rounded-2xl border border-slate/20 bg-ivory p-5 shadow-sm">
        <h2 className="text-base font-semibold text-navy">Constraint-Validated Transfer Proposals</h2>
        <div className="mt-3 space-y-3">
          {(redistribution?.auto_proposals ?? []).map((p) => (
            <div
              key={`${p.source_batch_id}-${p.target_facility_id}`}
              className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-lavender/50 bg-lilac/30 p-4"
            >
              <div className="space-y-1">
                <p className="text-sm font-semibold text-navy">
                  {p.recommended_qty} units of {p.medicine_name} ({p.lot_number})
                </p>
                <p className="text-xs text-navy">
                  {p.source_facility_name} → {p.target_facility_name} • {p.distance_km} km • {p.estimated_transit_days}d transit
                </p>
                <p className="text-xs text-slate">{p.rationale}</p>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs font-semibold text-navy">
                  Saves {formatCurrency(p.estimated_savings_usd, currency)}
                </span>
                <button
                  type="button"
                  disabled={busyId === p.source_batch_id + p.target_facility_id}
                  onClick={() => handleCreateAuto(p)}
                  className="rounded-lg bg-navy px-3.5 py-2 text-xs font-medium text-ivory hover:opacity-90 disabled:opacity-50"
                >
                  Create Proposal
                </button>
              </div>
            </div>
          ))}
          {(redistribution?.auto_proposals.length ?? 0) === 0 && (
            <p className="text-xs text-slate">No eligible automated transfer proposals under current safety constraints.</p>
          )}
        </div>
      </div>

      {/* Persisted Orders */}
      <div className="overflow-x-auto rounded-2xl border border-slate/20 bg-ivory shadow-sm">
        <table className="w-full text-left text-xs">
          <thead className="bg-navy text-ivory">
            <tr>
              <th className="px-4 py-3">Order</th>
              <th className="px-4 py-3">Route & Medicine</th>
              <th className="px-4 py-3">Qty</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Physical Location</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate/15">
            {(redistribution?.orders ?? []).map((o) => (
              <tr key={o.id} className="hover:bg-lilac/30">
                <td className="px-4 py-3 font-medium text-navy">
                  {o.id}
                  {o.is_manual_override && (
                    <span className="ml-1 rounded bg-lavender/40 px-1.5 py-0.5 text-[10px]">Manual</span>
                  )}
                </td>
                <td className="px-4 py-3">
                  <p className="font-medium text-navy">{o.medicine_name}</p>
                  <p className="text-slate">
                    {o.source_facility_name} → {o.target_facility_name}
                  </p>
                </td>
                <td className="px-4 py-3 font-semibold">{o.quantity}</td>
                <td className="px-4 py-3">
                  <StatusBadge status={o.status} />
                </td>
                <td className="px-4 py-3 text-slate">{o.physical_location}</td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap gap-1.5">
                    {o.status === "proposed" && (
                      <>
                        <button
                          type="button"
                          onClick={() => handleQuickTransition(o, "approved")}
                          className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => handleQuickTransition(o, "rejected")}
                          className="rounded bg-coral/40 px-2 py-1 text-[11px] text-navy"
                        >
                          Reject
                        </button>
                      </>
                    )}
                    {o.status === "approved" && (
                      <>
                        <button
                          type="button"
                          onClick={() => handleQuickTransition(o, "in_transit")}
                          className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                        >
                          Dispatch
                        </button>
                        <button
                          type="button"
                          onClick={() => handleQuickTransition(o, "cancelled")}
                          className="rounded bg-coral/40 px-2 py-1 text-[11px] text-navy"
                        >
                          Cancel
                        </button>
                      </>
                    )}
                    {o.status === "in_transit" && (
                      <>
                        <button
                          type="button"
                          onClick={() => handleQuickTransition(o, "completed")}
                          className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                        >
                          Complete
                        </button>
                        <button
                          type="button"
                          onClick={() => handleQuickTransition(o, "failed_delivery")}
                          className="rounded bg-coral/40 px-2 py-1 text-[11px] text-navy"
                        >
                          Fail Delivery
                        </button>
                      </>
                    )}
                    {o.status === "failed_delivery" && (
                      <button
                        type="button"
                        onClick={() => handleQuickTransition(o, "return_in_transit")}
                        className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                      >
                        Initiate Return
                      </button>
                    )}
                    {o.status === "return_in_transit" && (
                      <button
                        type="button"
                        onClick={() => handleQuickTransition(o, "returned_to_origin")}
                        className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                      >
                        Return Inspection
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleViewCustody(o.id)}
                      className="rounded border border-slate/40 px-2 py-1 text-[11px] text-navy hover:bg-lilac"
                    >
                      Custody Log
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Transition Details Modal */}
      {actionOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy/50 p-4">
          <form onSubmit={handleModalSubmit} className="w-full max-w-md rounded-2xl bg-ivory p-6 shadow-xl space-y-3">
            <h3 className="text-base font-bold text-navy">
              Transition {actionOrder.order.id} → {actionOrder.target}
            </h3>
            {["rejected", "cancelled", "failed_delivery"].includes(actionOrder.target) && (
              <input
                type="text"
                required
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Reason (required)"
                className="w-full rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
              />
            )}
            {["in_transit", "failed_delivery", "return_in_transit"].includes(actionOrder.target) && (
              <>
                <input
                  type="text"
                  required
                  value={locNote}
                  onChange={(e) => setLocNote(e.target.value)}
                  placeholder="Physical location (e.g., Cold Van #4 / Carrier Hub)"
                  className="w-full rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
                />
                <input
                  type="text"
                  required
                  value={custodian}
                  onChange={(e) => setCustodian(e.target.value)}
                  placeholder="Responsible custodian (e.g., MedLogix Driver)"
                  className="w-full rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
                />
              </>
            )}
            {actionOrder.target === "returned_to_origin" && (
              <>
                <label className="flex items-center gap-2 text-xs font-medium text-navy">
                  <input
                    type="checkbox"
                    checked={inspPassed}
                    onChange={(e) => setInspPassed(e.target.checked)}
                  />
                  Physical inspection passed (safe to restock)
                </label>
                <input
                  type="text"
                  required
                  value={inspNote}
                  onChange={(e) => setInspNote(e.target.value)}
                  placeholder="Inspection note (required)"
                  className="w-full rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
                />
                {!inspPassed && (
                  <input
                    type="text"
                    required
                    value={quarLoc}
                    onChange={(e) => setQuarLoc(e.target.value)}
                    placeholder="Quarantine physical location"
                    className="w-full rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
                  />
                )}
              </>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setActionOrder(null)}
                className="rounded-lg border border-slate/30 px-3 py-1.5 text-xs text-navy"
              >
                Cancel
              </button>
              <button type="submit" className="rounded-lg bg-navy px-4 py-1.5 text-xs font-semibold text-ivory">
                Confirm
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Custody Timeline Drawer */}
      {custodyList && (
        <div className="rounded-2xl border border-lavender bg-lilac/40 p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-navy">Off-Site Custody Timeline — {custodyOrderId}</h3>
            <button type="button" onClick={() => setCustodyList(null)} className="text-xs text-slate underline">
              Close
            </button>
          </div>
          <div className="mt-3 space-y-2">
            {custodyList.map((c) => (
              <div key={c.id} className="rounded-xl border border-lavender/40 bg-ivory p-3 text-xs">
                <div className="flex items-center justify-between font-semibold text-navy">
                  <span>{c.custody_state}</span>
                  <span className="text-slate">{c.event_timestamp}</span>
                </div>
                <p className="mt-1 text-navy">
                  Location: {c.physical_location} • Custodian: {c.responsible_custodian} • Qty: {c.quantity}
                </p>
                <p className="text-slate">{c.event_notes}</p>
              </div>
            ))}
            {custodyList.length === 0 && <p className="text-xs text-slate">No custody events recorded yet.</p>}
          </div>
        </div>
      )}

      <AIExplainerPanel module="redistribution" facilityId={selectedFacilityId} />
    </div>
  );
}
