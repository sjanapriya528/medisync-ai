import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type {
  CurrencyMode,
  ExpirySummaryResponse,
  FacilitySummary,
  ProcurementListResponse,
  RedistributionListResponse,
  StockoutForecastItem,
} from "../api/types";
import { AIExplainerPanel } from "../components/AIExplainerDrawer";
import { RiskBadge } from "../components/Badges";
import { formatCurrency } from "../utils/format";

interface Props {
  facilities: FacilitySummary[];
  stockouts: StockoutForecastItem[];
  expiry: ExpirySummaryResponse | null;
  redistribution: RedistributionListResponse | null;
  procurement: ProcurementListResponse | null;
  currency: CurrencyMode;
  selectedFacilityId: string;
}

export function OverviewPage({
  facilities,
  stockouts,
  expiry,
  redistribution,
  procurement,
  currency,
  selectedFacilityId,
}: Props) {
  const criticalCount = stockouts.filter((s) => s.risk_level === "CRITICAL").length;
  const highCount = stockouts.filter((s) => s.risk_level === "HIGH").length;
  const proposalCount = redistribution?.auto_proposals.length ?? 0;
  const procCount = procurement?.recommendations.filter((r) => r.recommended_qty > 0).length ?? 0;

  const chartData = facilities.map((f) => ({
    name: f.name.replace(" Hospital", "").replace(" Clinic", "").replace(" Regional Depot", " Depot"),
    usable: f.usable_units,
    expiring30d: f.expiring_30d_units,
    critical: f.critical_stockouts,
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy">Network Supply Overview</h1>
        <p className="text-sm text-slate">
          Deterministic multi-facility stockout, expiry, redistribution, and procurement intelligence.
        </p>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-2xl border border-coral/60 bg-ivory p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-slate">Critical / High Stockouts</p>
          <p className="mt-2 text-3xl font-bold text-navy">
            {criticalCount} <span className="text-base font-medium text-slate">/ {highCount} high</span>
          </p>
          <span className="mt-2 inline-block rounded-full bg-coral/30 px-2 py-0.5 text-xs font-medium text-navy">
            Immediate Action
          </span>
        </div>

        <div className="rounded-2xl border border-slate/20 bg-ivory p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-slate">Expiry Value at Risk</p>
          <p className="mt-2 text-3xl font-bold text-navy">
            {formatCurrency(expiry?.total_value_at_risk_usd ?? 0, currency)}
          </p>
          <p className="mt-2 text-xs text-slate">
            {expiry?.total_projected_waste_units ?? 0} projected FEFO waste units
          </p>
        </div>

        <div className="rounded-2xl border border-lavender/60 bg-lilac/60 p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-slate">Safe Transfer Proposals</p>
          <p className="mt-2 text-3xl font-bold text-navy">{proposalCount}</p>
          <p className="mt-2 text-xs text-navy/80">Pre-validated against donor safety floor</p>
        </div>

        <div className="rounded-2xl border border-slate/20 bg-ivory p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-slate">Procurement Needed</p>
          <p className="mt-2 text-3xl font-bold text-navy">{procCount}</p>
          <p className="mt-2 text-xs text-slate">SKUs at or below Reorder Point</p>
        </div>
      </div>

      {/* Facility Stock & Risk Chart + Urgent Stockouts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 rounded-2xl border border-slate/20 bg-ivory p-5 shadow-sm">
          <h2 className="text-base font-semibold text-navy">Facility Usable vs. 30-Day Expiring Units</h2>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#EAE5F5" />
                <XAxis dataKey="name" tick={{ fill: "#74788A", fontSize: 12 }} />
                <YAxis tick={{ fill: "#74788A", fontSize: 12 }} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#FAF9F6", borderColor: "#A99BD8", color: "#20243A" }}
                />
                <Bar dataKey="usable" name="Usable Units" fill="#20243A" radius={[6, 6, 0, 0]} />
                <Bar dataKey="expiring30d" name="Expiring <=30d" fill="#E9A39A" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate/20 bg-ivory p-5 shadow-sm">
          <h2 className="text-base font-semibold text-navy">Top Urgent Stockouts</h2>
          <div className="mt-3 space-y-2.5">
            {stockouts.slice(0, 6).map((item) => (
              <div
                key={`${item.facility_id}-${item.medicine_id}`}
                className="flex items-center justify-between rounded-xl border border-slate/15 bg-ivory p-3"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-navy">{item.medicine_name}</p>
                  <p className="truncate text-xs text-slate">{item.facility_name}</p>
                </div>
                <div className="flex flex-col items-end gap-1">
                  <RiskBadge risk={item.risk_level} />
                  <span className="text-xs text-slate">
                    {item.doi_days !== null ? `${item.doi_days}d DOI` : "No/Zero demand"}
                  </span>
                </div>
              </div>
            ))}
            {stockouts.length === 0 && (
              <p className="text-xs text-slate">No stockout items in current filter.</p>
            )}
          </div>
        </div>
      </div>

      <AIExplainerPanel module="executive_brief" facilityId={selectedFacilityId} />
    </div>
  );
}
