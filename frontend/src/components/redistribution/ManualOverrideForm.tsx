import { useState } from "react";
import type { FacilitySummary, InventoryBatch } from "../../api/types";

interface Props {
  facilities: FacilitySummary[];
  batches: InventoryBatch[];
  busy: boolean;
  onSubmit: (payload: {
    source_facility_id: string;
    target_facility_id: string;
    medicine_id: string;
    source_batch_id: string;
    quantity: number;
    donor_min_protected_qty: number;
    override_reason: string;
    excess_evidence_note: string;
  }) => Promise<void>;
}

export function ManualOverrideForm({ facilities, batches, busy, onSubmit }: Props) {
  const [mBatchId, setMBatchId] = useState("");
  const [mTargetFac, setMTargetFac] = useState("");
  const [mQty, setMQty] = useState("20");
  const [mFloor, setMFloor] = useState("50");
  const [mReason, setMReason] = useState("");
  const [mEvidence, setMEvidence] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const batch = batches.find((b) => b.id === (mBatchId || batches[0]?.id));
    if (!batch) return;
    await onSubmit({
      source_facility_id: batch.facility_id,
      target_facility_id: mTargetFac || facilities.find((f) => f.id !== batch.facility_id)?.id || "",
      medicine_id: batch.medicine_id,
      source_batch_id: batch.id,
      quantity: parseInt(mQty, 10),
      donor_min_protected_qty: parseInt(mFloor, 10),
      override_reason: mReason.trim(),
      excess_evidence_note: mEvidence.trim(),
    });
  };

  return (
    <form onSubmit={handleSubmit} className="rounded-2xl border border-lavender bg-lilac/40 p-5 space-y-3">
      <h2 className="text-sm font-semibold text-navy">
        Manual Donor Override Proposal (Protected Floor + Evidence Required)
      </h2>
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
        disabled={busy}
        className="rounded-lg bg-navy px-4 py-2 text-xs font-semibold text-ivory disabled:opacity-50"
      >
        Submit Manual Proposal
      </button>
    </form>
  );
}
