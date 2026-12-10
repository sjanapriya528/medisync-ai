import type { CurrencyMode, RedistributionProposalPreview } from "../../api/types";
import { formatCurrency } from "../../utils/format";

interface Props {
  proposals: RedistributionProposalPreview[];
  currency: CurrencyMode;
  busyId: string | null;
  onCreateAuto: (proposal: RedistributionProposalPreview) => Promise<void>;
}

export function AutoProposalsList({ proposals, currency, busyId, onCreateAuto }: Props) {
  return (
    <div className="rounded-2xl border border-slate/20 bg-ivory p-5 shadow-sm">
      <h2 className="text-base font-semibold text-navy">Constraint-Validated Transfer Proposals</h2>
      <div className="mt-3 space-y-3">
        {proposals.map((p) => (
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
                onClick={() => onCreateAuto(p)}
                className="rounded-lg bg-navy px-3.5 py-2 text-xs font-medium text-ivory hover:opacity-90 disabled:opacity-50"
              >
                Create Proposal
              </button>
            </div>
          </div>
        ))}
        {proposals.length === 0 && (
          <p className="text-xs text-slate">No eligible automated transfer proposals under current safety constraints.</p>
        )}
      </div>
    </div>
  );
}
