import { useState } from "react";
import type { RedistributionOrder } from "../../api/types";

interface Props {
  order: RedistributionOrder;
  targetStatus: string;
  onClose: () => void;
  onConfirm: (payload: Record<string, unknown>) => Promise<void>;
}

export function TransitionModal({ order, targetStatus, onClose, onConfirm }: Props) {
  const [reason, setReason] = useState("");
  const [locNote, setLocNote] = useState("");
  const [custodian, setCustodian] = useState("");
  const [inspPassed, setInspPassed] = useState(true);
  const [inspNote, setInspNote] = useState("");
  const [quarLoc, setQuarLoc] = useState(`${order.source_facility_id} Quarantine Bay`);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload: Record<string, unknown> = { target_status: targetStatus };
    if (reason.trim()) payload.reason = reason.trim();
    if (locNote.trim()) payload.physical_location_note = locNote.trim();
    if (custodian.trim()) payload.responsible_custodian = custodian.trim();
    if (targetStatus === "returned_to_origin") {
      payload.inspection_passed = inspPassed;
      payload.inspection_note = inspNote.trim();
      if (!inspPassed) payload.quarantine_location = quarLoc.trim();
    }
    await onConfirm(payload);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy/50 p-4">
      <form onSubmit={handleSubmit} className="w-full max-w-md rounded-2xl bg-ivory p-6 shadow-xl space-y-3">
        <h3 className="text-base font-bold text-navy">
          Transition {order.id} → {targetStatus}
        </h3>
        {["rejected", "cancelled", "failed_delivery"].includes(targetStatus) && (
          <input
            type="text"
            required
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Reason (required)"
            className="w-full rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
          />
        )}
        {["in_transit", "failed_delivery", "return_in_transit"].includes(targetStatus) && (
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
        {targetStatus === "returned_to_origin" && (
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
            onClick={onClose}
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
  );
}
