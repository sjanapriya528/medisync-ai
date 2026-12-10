import { useState } from "react";
import { api } from "../api/client";
import type { InventoryMovement, QuarantinedInventory, QuarantineEvent } from "../api/types";
import { StatusBadge } from "../components/Badges";
import { useAuth } from "../context/AuthContext";

interface Props {
  quarantine: QuarantinedInventory[];
  movements: InventoryMovement[];
  onRefresh: () => Promise<void>;
}

export function QuarantineAuditPage({ quarantine, movements, onRefresh }: Props) {
  const { apiKey } = useAuth();
  const [selectedQ, setSelectedQ] = useState<QuarantinedInventory | null>(null);
  const [action, setAction] = useState<"reinspect" | "release" | "dispose">("reinspect");
  const [note, setNote] = useState("");
  const [disposalMethod, setDisposalMethod] = useState("");
  const [events, setEvents] = useState<QuarantineEvent[] | null>(null);
  const [eventsForId, setEventsForId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  const handleResolve = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!apiKey || !selectedQ) {
      setFeedback({ type: "err", msg: "Sign in with an Operator Key in the header to resolve quarantine." });
      return;
    }
    try {
      const updated = await api.resolveQuarantine(apiKey, selectedQ.id, {
        action,
        resolution_note: note.trim(),
        disposal_method: action === "dispose" ? disposalMethod.trim() : undefined,
      });
      setFeedback({ type: "ok", msg: `Quarantine ${updated.id} updated (${updated.status}).` });
      setSelectedQ(null);
      setNote("");
      setDisposalMethod("");
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Resolution failed" });
    }
  };

  const handleLoadEvents = async (qId: string) => {
    try {
      const list = await api.quarantineEvents(qId);
      setEvents(list);
      setEventsForId(qId);
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Failed to load events" });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy">Quarantine & Append-Only Audit Log</h1>
        <p className="text-sm text-slate">
          Isolated quarantined stock (excluded from usable inventory) and immutable movement history.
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

      {/* Quarantined Lots */}
      <div className="overflow-x-auto rounded-2xl border border-slate/20 bg-ivory shadow-sm">
        <div className="border-b border-slate/15 px-4 py-3">
          <h2 className="text-sm font-semibold text-navy">Quarantined Inventory</h2>
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-navy text-ivory">
            <tr>
              <th className="px-4 py-2.5">ID / Lot</th>
              <th className="px-4 py-2.5">Facility & Medicine</th>
              <th className="px-4 py-2.5">Qty</th>
              <th className="px-4 py-2.5">Location</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate/15">
            {quarantine.map((q) => (
              <tr key={q.id} className="hover:bg-lilac/30">
                <td className="px-4 py-2.5 font-medium text-navy">
                  {q.id} <span className="text-slate">({q.lot_number})</span>
                </td>
                <td className="px-4 py-2.5">
                  <p className="font-medium text-navy">{q.medicine_name}</p>
                  <p className="text-slate">{q.facility_name}</p>
                </td>
                <td className="px-4 py-2.5 font-semibold">{q.quantity}</td>
                <td className="px-4 py-2.5 text-slate">{q.quarantine_location}</td>
                <td className="px-4 py-2.5">
                  <StatusBadge status={q.status} />
                </td>
                <td className="px-4 py-2.5 flex gap-1.5">
                  {q.status === "quarantined" && (
                    <button
                      type="button"
                      onClick={() => setSelectedQ(q)}
                      className="rounded bg-navy px-2.5 py-1 text-[11px] text-ivory"
                    >
                      Resolve
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleLoadEvents(q.id)}
                    className="rounded border border-slate/40 px-2.5 py-1 text-[11px] text-navy hover:bg-lilac"
                  >
                    Events
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {events && (
        <div className="rounded-2xl border border-lavender bg-lilac/40 p-4">
          <div className="flex justify-between items-center">
            <h3 className="text-xs font-semibold text-navy">Quarantine Events — {eventsForId}</h3>
            <button type="button" onClick={() => setEvents(null)} className="text-xs text-slate underline">
              Close
            </button>
          </div>
          <div className="mt-2 space-y-1.5">
            {events.map((ev) => (
              <div key={ev.id} className="rounded-lg bg-ivory px-3 py-2 text-xs flex justify-between">
                <span>
                  <strong className="text-navy">{ev.event_type}</strong> ({ev.quantity}) — {ev.reason}
                </span>
                <span className="text-slate">
                  {ev.actor} • {ev.event_timestamp}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {selectedQ && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy/50 p-4">
          <form onSubmit={handleResolve} className="w-full max-w-md rounded-2xl bg-ivory p-6 shadow-xl space-y-3">
            <h3 className="text-base font-bold text-navy">Resolve Quarantine {selectedQ.id}</h3>
            <select
              value={action}
              onChange={(e) => setAction(e.target.value as "reinspect" | "release" | "dispose")}
              className="w-full rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
            >
              <option value="reinspect">Log Reinspection</option>
              <option value="release">Release to Usable Stock (unexpired only)</option>
              <option value="dispose">Audited Disposal</option>
            </select>
            <input
              type="text"
              required
              minLength={3}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Resolution / inspection note"
              className="w-full rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
            />
            {action === "dispose" && (
              <input
                type="text"
                required
                minLength={3}
                value={disposalMethod}
                onChange={(e) => setDisposalMethod(e.target.value)}
                placeholder="Disposal method (e.g., Certified Bio-Incineration)"
                className="w-full rounded-lg border border-slate/30 bg-ivory px-3 py-2 text-xs text-navy"
              />
            )}
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setSelectedQ(null)} className="rounded-lg border border-slate/30 px-3 py-1.5 text-xs">
                Cancel
              </button>
              <button type="submit" className="rounded-lg bg-navy px-4 py-1.5 text-xs font-semibold text-ivory">
                Submit
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Immutable Inventory Movements */}
      <div className="overflow-x-auto rounded-2xl border border-slate/20 bg-ivory shadow-sm">
        <div className="border-b border-slate/15 px-4 py-3">
          <h2 className="text-sm font-semibold text-navy">Immutable Inventory Movement Ledger (Append-Only)</h2>
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-lilac text-navy">
            <tr>
              <th className="px-4 py-2.5">Timestamp</th>
              <th className="px-4 py-2.5">Type</th>
              <th className="px-4 py-2.5">Facility / Batch</th>
              <th className="px-4 py-2.5">Delta</th>
              <th className="px-4 py-2.5">Balance</th>
              <th className="px-4 py-2.5">Actor & Reason</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate/15">
            {movements.slice(0, 40).map((m) => (
              <tr key={m.id}>
                <td className="px-4 py-2 text-slate">{m.created_at}</td>
                <td className="px-4 py-2 font-medium text-navy">{m.movement_type}</td>
                <td className="px-4 py-2">
                  {m.facility_id} • {m.batch_id}
                </td>
                <td className="px-4 py-2 font-semibold">{m.quantity_delta > 0 ? `+${m.quantity_delta}` : m.quantity_delta}</td>
                <td className="px-4 py-2">{m.balance_after}</td>
                <td className="px-4 py-2 text-slate">
                  <span className="font-medium text-navy">{m.actor}</span>: {m.reason}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
