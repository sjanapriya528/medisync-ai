import { useState } from "react";
import { api } from "../api/client";
import type {
  CurrencyMode,
  CustodyEvent,
  FacilitySummary,
  InventoryBatch,
  RedistributionListResponse,
  RedistributionOrder,
  RedistributionProposalPreview,
} from "../api/types";
import { AIExplainerPanel } from "../components/AIExplainerDrawer";
import { AutoProposalsList } from "../components/redistribution/AutoProposalsList";
import { CustodyTimelineDrawer } from "../components/redistribution/CustodyTimelineDrawer";
import { ManualOverrideForm } from "../components/redistribution/ManualOverrideForm";
import { RedistributionOrdersTable } from "../components/redistribution/RedistributionOrdersTable";
import { TransitionModal } from "../components/redistribution/TransitionModal";
import { useAuth } from "../context/AuthContext";

interface Props {
  redistribution: RedistributionListResponse | null;
  facilities: FacilitySummary[];
  batches: InventoryBatch[];
  currency: CurrencyMode;
  selectedFacilityId: string;
  onRefresh: () => Promise<void>;
}

export function RedistributionPage({
  redistribution,
  facilities,
  batches,
  currency,
  selectedFacilityId,
  onRefresh,
}: Props) {
  const { apiKey } = useAuth();
  const [busyId, setBusyId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);
  const [custodyList, setCustodyList] = useState<CustodyEvent[] | null>(null);
  const [custodyOrderId, setCustodyOrderId] = useState<string | null>(null);
  const [actionOrder, setActionOrder] = useState<{ order: RedistributionOrder; target: string } | null>(null);
  const [showManual, setShowManual] = useState(false);

  const requireKey = () => {
    if (!apiKey) {
      setFeedback({ type: "err", msg: "Sign in with an Operator Key in the header to execute transfers." });
      return false;
    }
    return true;
  };

  const handleCreateAuto = async (p: RedistributionProposalPreview) => {
    if (!requireKey() || !apiKey) return;
    setBusyId(p.source_batch_id + p.target_facility_id);
    setFeedback(null);
    try {
      const created = await api.proposeAutoTransfer(apiKey, {
        source_facility_id: p.source_facility_id,
        target_facility_id: p.target_facility_id,
        medicine_id: p.medicine_id,
        source_batch_id: p.source_batch_id,
        quantity: p.recommended_qty,
      });
      setFeedback({ type: "ok", msg: `Created proposal ${created.id} (${created.quantity} units).` });
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Failed to create proposal" });
    } finally {
      setBusyId(null);
    }
  };

  const handleQuickTransition = async (order: RedistributionOrder, target: string) => {
    if (!requireKey() || !apiKey) return;
    if (["in_transit", "failed_delivery", "return_in_transit", "returned_to_origin", "cancelled", "rejected"].includes(target)) {
      setActionOrder({ order, target });
      return;
    }
    setBusyId(order.id);
    setFeedback(null);
    try {
      const updated = await api.transitionTransfer(apiKey, order.id, { target_status: target });
      setFeedback({ type: "ok", msg: `Order ${updated.id} transitioned to ${updated.status}.` });
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Transition failed" });
    } finally {
      setBusyId(null);
    }
  };

  const handleModalConfirm = async (payload: Record<string, unknown>) => {
    if (!apiKey || !actionOrder) return;
    setBusyId(actionOrder.order.id);
    setFeedback(null);
    try {
      const updated = await api.transitionTransfer(apiKey, actionOrder.order.id, payload);
      setFeedback({ type: "ok", msg: `Order ${updated.id} -> ${updated.status} (${updated.physical_location}).` });
      setActionOrder(null);
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Transition failed" });
    } finally {
      setBusyId(null);
    }
  };

  const handleManualSubmit = async (payload: {
    source_facility_id: string;
    target_facility_id: string;
    medicine_id: string;
    source_batch_id: string;
    quantity: number;
    donor_min_protected_qty: number;
    override_reason: string;
    excess_evidence_note: string;
  }) => {
    if (!requireKey() || !apiKey) return;
    setBusyId("manual");
    setFeedback(null);
    try {
      const res = await api.proposeManualTransfer(apiKey, payload);
      setFeedback({
        type: "ok",
        msg: res.deduplicated
          ? `Deduplicated existing manual proposal ${res.order.id}.`
          : `Created manual proposal ${res.order.id}.`,
      });
      setShowManual(false);
      await onRefresh();
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Manual proposal rejected" });
    } finally {
      setBusyId(null);
    }
  };

  const handleViewCustody = async (orderId: string) => {
    try {
      const events = await api.custodyEvents(orderId);
      setCustodyOrderId(orderId);
      setCustodyList(events);
    } catch (err) {
      setFeedback({ type: "err", msg: err instanceof Error ? err.message : "Could not load custody events" });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy">Smart Resource Redistribution</h1>
          <p className="text-sm text-slate">
            Aggregate donor safety-floor protection, cold-chain validation, atomic reservations, and off-site custody tracking.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowManual((v) => !v)}
          className="rounded-xl bg-navy px-4 py-2 text-xs font-semibold text-ivory hover:opacity-90"
        >
          {showManual ? "Close Manual Override" : "+ Manual Override Proposal"}
        </button>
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

      {showManual && (
        <ManualOverrideForm
          facilities={facilities}
          batches={batches}
          busy={busyId === "manual"}
          onSubmit={handleManualSubmit}
        />
      )}

      <AutoProposalsList
        proposals={redistribution?.auto_proposals ?? []}
        currency={currency}
        busyId={busyId}
        onCreateAuto={handleCreateAuto}
      />

      <RedistributionOrdersTable
        orders={redistribution?.orders ?? []}
        onTransition={handleQuickTransition}
        onViewCustody={handleViewCustody}
      />

      {actionOrder && (
        <TransitionModal
          order={actionOrder.order}
          targetStatus={actionOrder.target}
          onClose={() => setActionOrder(null)}
          onConfirm={handleModalConfirm}
        />
      )}

      {custodyList && (
        <CustodyTimelineDrawer
          orderId={custodyOrderId}
          events={custodyList}
          onClose={() => setCustodyList(null)}
        />
      )}

      <AIExplainerPanel module="redistribution" facilityId={selectedFacilityId} />
    </div>
  );
}
