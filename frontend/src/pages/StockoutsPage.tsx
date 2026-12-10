import { useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { StockoutForecastItem } from "../api/types";
import { AIExplainerPanel } from "../components/AIExplainerDrawer";
import { ConfidenceBadge, RiskBadge } from "../components/Badges";

interface Props {
  stockouts: StockoutForecastItem[];
  selectedFacilityId: string;
}

export function StockoutsPage({ stockouts, selectedFacilityId }: Props) {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const activeItem = stockouts[selectedIdx] ?? stockouts[0] ?? null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy">Predictive Stockout Intelligence</h1>
        <p className="text-sm text-slate">
          Missing-data-aware EWMA demand, spike detection, safety stock, ROP, and explicit forecast confidence.
        </p>
      </div>

      {activeItem && (
        <div className="rounded-2xl border border-slate/20 bg-ivory p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-navy">
                60-Day Consumption vs. EWMA Baseline — {activeItem.facility_name} • {activeItem.medicine_name}
              </h2>
              <p className="text-xs text-slate">
                Observed: {activeItem.observed_days}/60 days • Missing: {activeItem.missing_days} • Zero days:{" "}
                {activeItem.zero_consumption_days} • Method: {activeItem.forecast_method}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <RiskBadge risk={activeItem.risk_level} />
              <ConfidenceBadge confidence={activeItem.forecast_confidence} />
            </div>
          </div>

          <div className="mt-4 h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={activeItem.history_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#EAE5F5" />
                <XAxis dataKey="date" tick={{ fill: "#74788A", fontSize: 10 }} minTickGap={25} />
                <YAxis tick={{ fill: "#74788A", fontSize: 11 }} />
                <Tooltip contentStyle={{ backgroundColor: "#FAF9F6", borderColor: "#A99BD8", color: "#20243A" }} />
                <Line
                  type="monotone"
                  dataKey="observed_units"
                  name="Observed Consumption"
                  stroke="#20243A"
                  strokeWidth={2}
                  dot={false}
                  connectNulls={false}
                />
                <Line
                  type="monotone"
                  dataKey="ewma_baseline"
                  name="EWMA Baseline"
                  stroke="#A99BD8"
                  strokeWidth={2}
                  dot={false}
                  connectNulls={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      <div className="overflow-x-auto rounded-2xl border border-slate/20 bg-ivory shadow-sm">
        <table className="w-full text-left text-xs">
          <thead className="bg-navy text-ivory">
            <tr>
              <th className="px-4 py-3">Facility</th>
              <th className="px-4 py-3">Medicine</th>
              <th className="px-4 py-3">Usable</th>
              <th className="px-4 py-3">Est. Daily</th>
              <th className="px-4 py-3">ROP / SS</th>
              <th className="px-4 py-3">DOI</th>
              <th className="px-4 py-3">Risk</th>
              <th className="px-4 py-3">Confidence & Regime</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate/15">
            {stockouts.map((s, idx) => (
              <tr
                key={`${s.facility_id}-${s.medicine_id}`}
                onClick={() => setSelectedIdx(idx)}
                className={`cursor-pointer hover:bg-lilac/40 ${idx === selectedIdx ? "bg-lilac/50" : ""}`}
              >
                <td className="px-4 py-2.5 font-medium text-navy">{s.facility_name}</td>
                <td className="px-4 py-2.5">{s.medicine_name}</td>
                <td className="px-4 py-2.5 font-semibold">{s.usable_stock}</td>
                <td className="px-4 py-2.5">
                  {s.predicted_daily_demand !== null ? `${s.predicted_daily_demand}/${s.unit}` : "—"}
                </td>
                <td className="px-4 py-2.5 text-slate">
                  {s.reorder_point !== null ? `${s.reorder_point} / ${s.safety_stock}` : "—"}
                </td>
                <td className="px-4 py-2.5 font-semibold">
                  {s.doi_days !== null ? `${s.doi_days}d` : "N/A"}
                </td>
                <td className="px-4 py-2.5">
                  <RiskBadge risk={s.risk_level} />
                </td>
                <td className="px-4 py-2.5">
                  <div className="flex items-center gap-1.5">
                    <ConfidenceBadge confidence={s.forecast_confidence} />
                    <span className="text-[11px] text-slate">{s.demand_regime}</span>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <AIExplainerPanel module="stockouts" facilityId={selectedFacilityId} />
    </div>
  );
}
