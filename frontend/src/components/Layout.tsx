import React, { useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowLeftRight,
  Building2,
  ClipboardList,
  KeyRound,
  LogOut,
  Menu,
  PackageCheck,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import type { CurrencyMode, FacilitySummary, HealthResponse } from "../api/types";
import { useAuth } from "../context/AuthContext";

export type NavTab =
  | "overview"
  | "inventory"
  | "stockouts"
  | "expiry"
  | "redistribution"
  | "procurement"
  | "quarantine"
  | "ai";

interface LayoutProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  facilities: FacilitySummary[];
  selectedFacilityId: string;
  onSelectFacility: (id: string) => void;
  currency: CurrencyMode;
  onToggleCurrency: () => void;
  health: HealthResponse | null;
  onResetDemo: () => Promise<void>;
  children: React.ReactNode;
}

const NAV_ITEMS: { id: NavTab; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: "overview", label: "Overview", icon: Activity },
  { id: "inventory", label: "Facilities & Stock", icon: Building2 },
  { id: "stockouts", label: "Stockout Intelligence", icon: AlertTriangle },
  { id: "expiry", label: "Expiry Intelligence", icon: ClipboardList },
  { id: "redistribution", label: "Smart Redistribution", icon: ArrowLeftRight },
  { id: "procurement", label: "Procurement", icon: PackageCheck },
  { id: "quarantine", label: "Quarantine & Audit", icon: ShieldAlert },
  { id: "ai", label: "AI Decision Brief", icon: Sparkles },
];

export function Layout({
  activeTab,
  onSelectTab,
  facilities,
  selectedFacilityId,
  onSelectFacility,
  currency,
  onToggleCurrency,
  health,
  onResetDemo,
  children,
}: LayoutProps) {
  const { apiKey, actor, signIn, signInAsDemo, signOut } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [showSignIn, setShowSignIn] = useState(false);
  const [keyInput, setKeyInput] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);
  const [authBusy, setAuthBusy] = useState(false);

  const handleSignInSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthBusy(true);
    setAuthError(null);
    try {
      await signIn(keyInput);
      setKeyInput("");
      setShowSignIn(false);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Invalid Operator Key");
    } finally {
      setAuthBusy(false);
    }
  };

  const handleDemoSignIn = async () => {
    setAuthBusy(true);
    setAuthError(null);
    try {
      await signInAsDemo();
      setShowSignIn(false);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Demo sign-in unavailable");
    } finally {
      setAuthBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-ivory text-navy flex flex-col lg:flex-row">
      {/* Sidebar (Desktop & Mobile Drawer) */}
      <aside
        className={`${
          mobileOpen ? "fixed inset-y-0 left-0 z-40 flex" : "hidden"
        } w-64 flex-col bg-navy text-ivory lg:static lg:flex shrink-0`}
      >
        <div className="flex items-center justify-between border-b border-slate/30 px-5 py-4">
          <div>
            <span className="text-lg font-bold tracking-tight text-ivory">MediSync</span>
            <span className="ml-1.5 rounded bg-lavender px-1.5 py-0.5 text-xs font-semibold text-navy">
              AI
            </span>
            <p className="mt-0.5 text-[11px] text-lavender">Supply Intelligence</p>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="lg:hidden text-ivory"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectTab(item.id);
                  setMobileOpen(false);
                }}
                className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-sm font-medium transition ${
                  active
                    ? "bg-lilac text-navy font-semibold"
                    : "text-ivory/80 hover:bg-slate/20 hover:text-ivory"
                }`}
              >
                <Icon className={`h-4 w-4 ${active ? "text-navy" : "text-lavender"}`} />
                {item.label}
              </button>
            );
          })}
        </nav>

        <div className="border-t border-slate/30 p-4 text-xs text-ivory/75">
          <p className="font-medium text-lavender">
            {health?.persistence_mode === "ephemeral_seeded_demo"
              ? "Demo Mode (Ephemeral SQLite)"
              : "Production Mode"}
          </p>
          <p className="mt-1 text-[11px] text-ivory/60">
            Resets to deterministic baseline on container restart.
          </p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Top Header */}
        <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-slate/20 bg-ivory/95 px-4 py-3 backdrop-blur lg:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-slate/30 p-1.5 text-navy lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <select
              aria-label="Facility Filter"
              value={selectedFacilityId}
              onChange={(e) => onSelectFacility(e.target.value)}
              className="rounded-lg border border-slate/30 bg-ivory px-3 py-1.5 text-sm font-medium text-navy focus:border-navy focus:outline-none"
            >
              <option value="">All Network Facilities</option>
              {facilities.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name} ({f.facility_type})
                </option>
              ))}
            </select>
            {health?.persistence_mode === "ephemeral_seeded_demo" && (
              <span className="hidden sm:inline-flex items-center rounded-full bg-lilac px-2.5 py-0.5 text-xs font-medium text-navy">
                Demo Mode — Ephemeral SQLite
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={onToggleCurrency}
              className="rounded-lg border border-slate/30 bg-ivory px-2.5 py-1.5 text-xs font-semibold text-navy hover:bg-lilac"
            >
              {currency === "USD" ? "USD $" : "INR ₹"}
            </button>

            {apiKey && health?.persistence_mode === "ephemeral_seeded_demo" && (
              <button
                type="button"
                onClick={onResetDemo}
                className="inline-flex items-center gap-1 rounded-lg border border-slate/30 bg-ivory px-2.5 py-1.5 text-xs font-medium text-navy hover:bg-lilac"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reset Demo
              </button>
            )}

            {actor ? (
              <div className="flex items-center gap-2 rounded-lg bg-lilac px-3 py-1.5 text-xs font-medium text-navy">
                <span>Operator: {actor}</span>
                <button
                  type="button"
                  onClick={signOut}
                  className="inline-flex items-center gap-1 rounded bg-navy px-2 py-0.5 text-[11px] text-ivory hover:opacity-90"
                >
                  <LogOut className="h-3 w-3" />
                  Sign Out
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setShowSignIn((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-navy px-3 py-1.5 text-xs font-medium text-ivory hover:opacity-90"
              >
                <KeyRound className="h-3.5 w-3.5 text-lavender" />
                Operator Sign-In
              </button>
            )}
          </div>
        </header>

        {/* Operator Key Sign-In Popover */}
        {showSignIn && !actor && (
          <div className="border-b border-lavender bg-lilac px-4 py-3 lg:px-6">
            <form onSubmit={handleSignInSubmit} className="flex flex-wrap items-center gap-2">
              <input
                type="password"
                value={keyInput}
                onChange={(e) => setKeyInput(e.target.value)}
                placeholder="Enter Operator X-API-Key (kept in memory only)"
                className="w-72 rounded-lg border border-lavender bg-ivory px-3 py-1.5 text-xs text-navy focus:border-navy focus:outline-none"
              />
              <button
                type="submit"
                disabled={authBusy || !keyInput.trim()}
                className="rounded-lg bg-navy px-3 py-1.5 text-xs font-medium text-ivory disabled:opacity-50"
              >
                Verify & Sign In
              </button>
              {health?.persistence_mode === "ephemeral_seeded_demo" && (
                <button
                  type="button"
                  onClick={handleDemoSignIn}
                  disabled={authBusy}
                  className="rounded-lg bg-lavender px-3 py-1.5 text-xs font-semibold text-navy hover:opacity-90"
                >
                  Sign in as Demo Coordinator
                </button>
              )}
              {authError && <span className="text-xs font-medium text-navy bg-coral/40 px-2 py-1 rounded">{authError}</span>}
            </form>
          </div>
        )}

        <main className="flex-1 p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
}
