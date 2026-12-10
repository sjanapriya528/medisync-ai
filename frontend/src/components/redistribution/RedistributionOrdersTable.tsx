import type { RedistributionOrder } from "../../api/types";
import { StatusBadge } from "../Badges";

interface Props {
  orders: RedistributionOrder[];
  onTransition: (order: RedistributionOrder, targetStatus: string) => void;
  onViewCustody: (orderId: string) => void;
}

export function RedistributionOrdersTable({ orders, onTransition, onViewCustody }: Props) {
  return (
    <div className="overflow-x-auto rounded-2xl border border-slate/20 bg-ivory shadow-sm">
      <table className="w-full text-left text-xs">
        <thead className="bg-navy text-ivory">
          <tr>
            <th className="px-4 py-3">Order</th>
            <th className="px-4 py-3">Route & Medicine</th>
            <th className="px-4 py-3">Qty</th>
            <th className="px-4 py-3">Status</th>
            <th className="px-4 py-3">Physical Location</th>
            <th className="px-4 py-3">Actions</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate/15">
          {orders.map((o) => (
            <tr key={o.id} className="hover:bg-lilac/30">
              <td className="px-4 py-3 font-medium text-navy">
                {o.id}
                {o.is_manual_override && (
                  <span className="ml-1 rounded bg-lavender/40 px-1.5 py-0.5 text-[10px]">Manual</span>
                )}
              </td>
              <td className="px-4 py-3">
                <p className="font-medium text-navy">{o.medicine_name}</p>
                <p className="text-slate">
                  {o.source_facility_name} → {o.target_facility_name}
                </p>
              </td>
              <td className="px-4 py-3 font-semibold">{o.quantity}</td>
              <td className="px-4 py-3">
                <StatusBadge status={o.status} />
              </td>
              <td className="px-4 py-3 text-slate">{o.physical_location}</td>
              <td className="px-4 py-3">
                <div className="flex flex-wrap gap-1.5">
                  {o.status === "proposed" && (
                    <>
                      <button
                        type="button"
                        onClick={() => onTransition(o, "approved")}
                        className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => onTransition(o, "rejected")}
                        className="rounded bg-coral/40 px-2 py-1 text-[11px] text-navy"
                      >
                        Reject
                      </button>
                    </>
                  )}
                  {o.status === "approved" && (
                    <>
                      <button
                        type="button"
                        onClick={() => onTransition(o, "in_transit")}
                        className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                      >
                        Dispatch
                      </button>
                      <button
                        type="button"
                        onClick={() => onTransition(o, "cancelled")}
                        className="rounded bg-coral/40 px-2 py-1 text-[11px] text-navy"
                      >
                        Cancel
                      </button>
                    </>
                  )}
                  {o.status === "in_transit" && (
                    <>
                      <button
                        type="button"
                        onClick={() => onTransition(o, "completed")}
                        className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                      >
                        Complete
                      </button>
                      <button
                        type="button"
                        onClick={() => onTransition(o, "failed_delivery")}
                        className="rounded bg-coral/40 px-2 py-1 text-[11px] text-navy"
                      >
                        Fail Delivery
                      </button>
                    </>
                  )}
                  {o.status === "failed_delivery" && (
                    <button
                      type="button"
                      onClick={() => onTransition(o, "return_in_transit")}
                      className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                    >
                      Initiate Return
                    </button>
                  )}
                  {o.status === "return_in_transit" && (
                    <button
                      type="button"
                      onClick={() => onTransition(o, "returned_to_origin")}
                      className="rounded bg-navy px-2 py-1 text-[11px] text-ivory"
                    >
                      Return Inspection
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onViewCustody(o.id)}
                    className="rounded border border-slate/40 px-2 py-1 text-[11px] text-navy hover:bg-lilac"
                  >
                    Custody Log
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
