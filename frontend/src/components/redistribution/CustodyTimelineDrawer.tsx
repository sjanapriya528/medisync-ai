import type { CustodyEvent } from "../../api/types";

interface Props {
  orderId: string | null;
  events: CustodyEvent[];
  onClose: () => void;
}

export function CustodyTimelineDrawer({ orderId, events, onClose }: Props) {
  return (
    <div className="rounded-2xl border border-lavender bg-lilac/40 p-5">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-navy">Off-Site Custody Timeline — {orderId}</h3>
        <button type="button" onClick={onClose} className="text-xs text-slate underline">
          Close
        </button>
      </div>
      <div className="mt-3 space-y-2">
        {events.map((c) => (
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
        {events.length === 0 && <p className="text-xs text-slate">No custody events recorded yet.</p>}
      </div>
    </div>
  );
}
