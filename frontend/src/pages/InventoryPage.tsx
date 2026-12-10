import { useState } from "react";
import { api } from "../api/client";
import type { FacilitySummary, InventoryBatch } from "../api/types";
import { useAuth } from "../context/AuthContext";

interface Props {
  facilities: FacilitySummary[];
  batches: InventoryBatch[];
  onRefresh: () => Promise<void>;
}

export function InventoryPage({ facilities, batches, onRefresh }: Props) {
  const { apiKey } = useAuth();
  const [batchId, setBatchId] = useState("");
  const [movType, setMovType] = useState<"receipt" | "consumption" | "adjustment">("receipt");
  const [qty, setQty] = useState("10");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  const handleAdjust = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!apiKey) {
      setFeedback({ type: "err", msg: "Sign in with an Operator Key in the header to adjust inventory." });
      return;
    }
    const parsed = parseInt(qty, 10);
    if (isNaN(parsed) || parsed === 0) {
      setFeedback({ type: "err", msg: "Enter a valid non-zero integer quantity." });
      return;
    }
    const delta = movType === "consumption" ? -Math.abs(parsed) : parsed;
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.adjustInventory(apiKey, {
        batch_id: batchId || batches[0]?.id || "",
        movement_type: movType,
        quantity_delta: delta,
        reason: reason.trim(),
      });
      setFeedback({ type: "ok", msg: `Recorded ${res.movement_type} (${res.quantity_delta}). New balance: ${res.balance_after}.` });
      setReason("");
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Adjustment failed" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy">Facilities & Batch Inventory</h1>
        <p className="text-sm text-slate">Multi-facility cold-chain capabilities, batch lots, and lineage tracking.</p>
      </div>

      {/* Facility Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {facilities.map((f) => (
          <div key={f.id} className="rounded-2xl border border-slate/20 bg-ivory p-4 shadow-sm">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-sm font-semibold text-navy">{f.name}</h3>
                <p className="text-xs text-slate capitalize">{f.facility_type} • {f.region}</p>
              </div>
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                  f.has_cold_chain ? "bg-lilac text-navy" : "bg-coral/30 text-navy"
                }`}
              >
                {f.has_cold_chain ? "Cold-Chain" : "Ambient Only"}
              </span>
            </div>
            <div className="mt-3 grid grid-cols-3 gap-2 border-t border-slate/15 pt-3 text-center">
              <div>
                <p className="text-xs text-slate">Usable</p>
                <p className="text-sm font-bold text-navy">{f.usable_units}</p>
              </div>
              <div>
                <p className="text-xs text-slate">Critical</p>
                <p className="text-sm font-bold text-navy">{f.critical_stockouts}</p>
              </div>
              <div>
                <p className="text-xs text-slate">Lead Time</p>
                <p className="text-sm font-bold text-navy">{f.lead_time_days}d</p>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Atomic Inventory Adjustment Form */}
      <div className="rounded-2xl border border-lavender/50 bg-lilac/40 p-5">
        <h2 className="text-base font-semibold text-navy">Record Atomic Inventory Movement</h2>
        <form onSubmit={handleAdjust} className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-5">
          <select
            value={batchId || batches[0]?.id || ""}
            onChange={(e) => setBatchId(e.target.value)}
            className="rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
          >
            {batches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.id} • {b.facility_name} • {b.medicine_name} ({b.available_quantity} avail)
              </option>
            ))}
          </select>
          <select
            value={movType}
            onChange={(e) => setMovType(e.target.value as "receipt" | "consumption" | "adjustment")}
            className="rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
          >
            <option value="receipt">Receipt (+)</option>
            <option value="consumption">Consumption (-)</option>
            <option value="adjustment">Adjustment (+/-)</option>
          </select>
          <input
            type="number"
            value={qty}
            onChange={(e) => setQty(e.target.value)}
            placeholder="Quantity"
            className="rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
          />
          <input
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            required
            minLength={3}
            placeholder="Audit reason (min 3 chars)"
            className="rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
          />
          <button
            type="submit"
            disabled={busy || batches.length === 0}
            className="rounded-lg bg-navy px-4 py-2 text-xs font-semibold text-ivory hover:opacity-90 disabled:opacity-50"
          >
            {busy ? "Saving..." : "Submit Movement"}
          </button>
        </form>
        {feedback && (
          <p
            className={`mt-2 rounded-lg px-3 py-1.5 text-xs font-medium ${
              feedback.type === "ok" ? "bg-lilac text-navy" : "bg-coral/30 text-navy"
            }`}
          >
            {feedback.msg}
          </p>
        )}
      </div>

      {/* Batch Table */}
      <div className="overflow-x-auto rounded-2xl border border-slate/20 bg-ivory shadow-sm">
        <table className="w-full text-left text-xs">
          <thead className="bg-navy text-ivory">
            <tr>
              <th className="px-4 py-3">Batch / Lot</th>
              <th className="px-4 py-3">Facility</th>
              <th className="px-4 py-3">Medicine</th>
              <th className="px-4 py-3">On Hand</th>
              <th className="px-4 py-3">Reserved</th>
              <th className="px-4 py-3">Available</th>
              <th className="px-4 py-3">Expiry</th>
              <th className="px-4 py-3">Origin Batch</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate/15">
            {batches.map((b) => (
              <tr key={b.id} className="hover:bg-lilac/30">
                <td className="px-4 py-2.5 font-medium text-navy">
                  {b.id} <span className="text-slate">({b.lot_number})</span>
                </td>
                <td className="px-4 py-2.5">{b.facility_name}</td>
                <td className="px-4 py-2.5">
                  {b.medicine_name}{" "}
                  {b.requires_cold_chain && (
                    <span className="ml-1 rounded bg-lilac px-1.5 py-0.5 text-[10px] text-navy">2-8°C</span>
                  )}
                </td>
                <td className="px-4 py-2.5 font-semibold">{b.quantity_on_hand}</td>
                <td className="px-4 py-2.5 text-slate">{b.reserved_quantity}</td>
                <td className="px-4 py-2.5 font-semibold text-navy">{b.available_quantity}</td>
                <td className="px-4 py-2.5">
                  <span className={b.days_to_expiry <= 30 ? "rounded bg-coral/40 px-2 py-0.5 font-medium" : ""}>
                    {b.expiry_date} ({b.days_to_expiry}d)
                  </span>
                </td>
                <td className="px-4 py-2.5 text-slate">{b.origin_batch_id ?? "Original Receipt"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
