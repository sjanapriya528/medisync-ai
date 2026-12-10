import { useCallback, useEffect, useState } from "react";
import { api } from "./api/client";
import type {
  CurrencyMode,
  ExpirySummaryResponse,
  FacilitySummary,
  HealthResponse,
  InventoryBatch,
  InventoryMovement,
  ProcurementListResponse,
  QuarantinedInventory,
  RedistributionListResponse,
  StockoutForecastItem,
} from "./api/types";
import { Layout, type NavTab } from "./components/Layout";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { AIBriefPage } from "./pages/AIBriefPage";
import { ExpiryPage } from "./pages/ExpiryPage";
import { InventoryPage } from "./pages/InventoryPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ProcurementPage } from "./pages/ProcurementPage";
import { QuarantineAuditPage } from "./pages/QuarantineAuditPage";
import { RedistributionPage } from "./pages/RedistributionPage";
import { StockoutsPage } from "./pages/StockoutsPage";

function MediSyncShell() {
  const { apiKey } = useAuth();
  const [activeTab, setActiveTab] = useState<NavTab>("overview");
  const [selectedFacilityId, setSelectedFacilityId] = useState("");
  const [currency, setCurrency] = useState<CurrencyMode>("USD");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [facilities, setFacilities] = useState<FacilitySummary[]>([]);
  const [batches, setBatches] = useState<InventoryBatch[]>([]);
  const [movements, setMovements] = useState<InventoryMovement[]>([]);
  const [quarantine, setQuarantine] = useState<QuarantinedInventory[]>([]);
  const [stockouts, setStockouts] = useState<StockoutForecastItem[]>([]);
  const [expiry, setExpiry] = useState<ExpirySummaryResponse | null>(null);
  const [redistribution, setRedistribution] = useState<RedistributionListResponse | null>(null);
  const [procurement, setProcurement] = useState<ProcurementListResponse | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const facParam = selectedFacilityId || undefined;
      const [h, f, b, m, q, s, e, r, p] = await Promise.all([
        api.health(),
        api.facilities(),
        api.inventory(facParam),
        api.movements(facParam),
        api.quarantine(facParam),
        api.stockouts(facParam),
        api.expiry(facParam),
        api.redistribution(facParam),
        api.procurement(facParam),
      ]);
      setHealth(h);
      setFacilities(f);
      setBatches(b);
      setMovements(m);
      setQuarantine(q);
      setStockouts(s);
      setExpiry(e);
      setRedistribution(r);
      setProcurement(p);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load MediSync AI data");
    } finally {
      setLoading(false);
    }
  }, [selectedFacilityId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleResetDemo = async () => {
    if (!apiKey) return;
    await api.resetDemo(apiKey);
    await loadAll();
  };

  return (
    <Layout
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      facilities={facilities}
      selectedFacilityId={selectedFacilityId}
      onSelectFacility={setSelectedFacilityId}
      currency={currency}
      onToggleCurrency={() => setCurrency((c) => (c === "USD" ? "INR" : "USD"))}
      health={health}
      onResetDemo={handleResetDemo}
    >
      {error && (
        <div className="mb-4 rounded-xl border border-coral bg-coral/30 px-4 py-3 text-xs font-medium text-navy">
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex h-64 items-center justify-center text-sm text-slate">
          Loading deterministic supply intelligence...
        </div>
      ) : (
        <>
          {activeTab === "overview" && (
            <OverviewPage
              facilities={facilities}
              stockouts={stockouts}
              expiry={expiry}
              redistribution={redistribution}
              procurement={procurement}
              currency={currency}
              selectedFacilityId={selectedFacilityId}
            />
          )}
          {activeTab === "inventory" && (
            <InventoryPage facilities={facilities} batches={batches} onRefresh={loadAll} />
          )}
          {activeTab === "stockouts" && (
            <StockoutsPage stockouts={stockouts} selectedFacilityId={selectedFacilityId} />
          )}
          {activeTab === "expiry" && (
            <ExpiryPage expiry={expiry} currency={currency} selectedFacilityId={selectedFacilityId} />
          )}
          {activeTab === "redistribution" && (
            <RedistributionPage
              redistribution={redistribution}
              facilities={facilities}
              batches={batches}
              currency={currency}
              selectedFacilityId={selectedFacilityId}
              onRefresh={loadAll}
            />
          )}
          {activeTab === "procurement" && (
            <ProcurementPage
              procurement={procurement}
              currency={currency}
              selectedFacilityId={selectedFacilityId}
              onRefresh={loadAll}
            />
          )}
          {activeTab === "quarantine" && (
            <QuarantineAuditPage quarantine={quarantine} movements={movements} onRefresh={loadAll} />
          )}
          {activeTab === "ai" && <AIBriefPage selectedFacilityId={selectedFacilityId} />}
        </>
      )}
    </Layout>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <MediSyncShell />
    </AuthProvider>
  );
}
