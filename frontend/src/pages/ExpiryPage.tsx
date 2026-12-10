import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { CurrencyMode, ExpirySummaryResponse } from "../api/types";
import { AIExplainerPanel } from "../components/AIExplainerDrawer";
import { formatCurrency } from "../utils/format";

interface Props {
  expiry: ExpirySummaryResponse | null;
  currency: CurrencyMode;
  selectedFacilityId: string;
}

export function ExpiryPage({ expiry, currency, selectedFacilityId }: Props) {
  const buckets = expiry?.bucket_totals ?? {};
  const chartData = [
    { bucket: "Expired", units: buckets["expired"] ?? 0 },
    { bucket: "0-30d", units: buckets["0-30d"] ?? 0 },
    { bucket: "31-60d", units: buckets["31-60d"] ?? 0 },
    { bucket: "61-90d", units: buckets["61-90d"] ?? 0 },
    { bucket: ">90d", units: buckets[">90d"] ?? 0 },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy">Medicine Expiry Intelligence (FEFO)</h1>
        <p className="text-sm text-slate">
          First-Expired-First-Out consumption simulation quantifying projected waste and value at risk.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-coral/60 bg-ivory p-4 shadow-sm">
          <p className="text-xs uppercase text-slate">Total Value at Risk</p>
          <p className="mt-1 text-2xl font-bold text-navy">
            {formatCurrency(expiry?.total_value_at_risk_usd ?? 0, currency)}
          </p>
        </div>
        <div className="rounded-2xl border border-slate/20 bg-ivory p-4 shadow-sm">
          <p className="text-xs uppercase text-slate">Projected Waste Units</p>
          <p className="mt-1 text-2xl font-bold text-navy">{expiry?.total_projected_waste_units ?? 0}</p>
        </div>
        <div className="rounded-2xl border border-lavender/50 bg-lilac/50 p-4 shadow-sm">
          <p className="text-xs uppercase text-slate">0–30 Day Expiring Units</p>
          <p className="mt-1 text-2xl font-bold text-navy">{buckets["0-30d"] ?? 0}</p>
        </div>
      </div>

      <div className="rounded-2xl border border-slate/20 bg-ivory p-5 shadow-sm">
        <h2 className="text-base font-semibold text-navy">Expiry Horizon Distribution</h2>
        <div className="mt-4 h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#EAE5F5" />
              <XAxis dataKey="bucket" tick={{ fill: "#74788A", fontSize: 12 }} />
              <YAxis tick={{ fill: "#74788A", fontSize: 12 }} />
              <Tooltip contentStyle={{ backgroundColor: "#FAF9F6", borderColor: "#A99BD8", color: "#20243A" }} />
              <Bar dataKey="units" name="Units" fill="#A99BD8" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="overflow-x-auto rounded-2xl border border-slate/20 bg-ivory shadow-sm">
        <table className="w-full text-left text-xs">
          <thead className="bg-navy text-ivory">
            <tr>
              <th className="px-4 py-3">Batch / Lot</th>
              <th className="px-4 py-3">Facility</th>
              <th className="px-4 py-3">Medicine</th>
              <th className="px-4 py-3">Expiry</th>
              <th className="px-4 py-3">Bucket</th>
              <th className="px-4 py-3">Available</th>
              <th className="px-4 py-3">Projected Waste</th>
              <th className="px-4 py-3">Value at Risk</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate/15">
            {(expiry?.items ?? []).map((item) => (
              <tr key={item.batch_id} className="hover:bg-lilac/30">
                <td className="px-4 py-2.5 font-medium text-navy">
                  {item.batch_id} <span className="text-slate">({item.lot_number})</span>
                </td>
                <td className="px-4 py-2.5">{item.facility_name}</td>
                <td className="px-4 py-2.5">{item.medicine_name}</td>
                <td className="px-4 py-2.5">
                  {item.expiry_date} ({item.days_to_expiry}d)
                </td>
                <td className="px-4 py-2.5">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                      item.expiry_bucket === "0-30d" || item.expiry_bucket === "expired"
                        ? "bg-coral/40 text-navy"
                        : "bg-lilac text-navy"
                    }`}
                  >
                    {item.expiry_bucket}
                  </span>
                </td>
                <td className="px-4 py-2.5">{item.available_quantity}</td>
                <td className="px-4 py-2.5 font-semibold">
                  {item.manual_review_required ? (
                    <span className="rounded bg-lilac px-2 py-0.5 text-[11px]">Manual Review (no_data)</span>
                  ) : (
                    item.projected_waste_units
                  )}
                </td>
                <td className="px-4 py-2.5 font-semibold text-navy">
                  {formatCurrency(item.value_at_risk_usd, currency)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <AIExplainerPanel module="expiry" facilityId={selectedFacilityId} />
    </div>
  );
}
