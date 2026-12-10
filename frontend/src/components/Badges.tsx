export function RiskBadge({ risk }: { risk: string }) {
  const styles: Record<string, string> = {
    CRITICAL: "bg-coral text-navy font-semibold",
    HIGH: "bg-coral/40 text-navy font-semibold",
    MEDIUM: "bg-lilac text-navy font-medium",
    LOW: "bg-ivory border border-slate/30 text-slate",
    NO_DATA: "bg-slate/15 text-slate border border-slate/30",
  };
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs ${styles[risk] ?? styles.LOW}`}>
      {risk}
    </span>
  );
}

export function ConfidenceBadge({ confidence }: { confidence: string }) {
  const styles: Record<string, string> = {
    high: "bg-navy text-ivory",
    medium: "bg-lavender/30 text-navy border border-lavender",
    low: "bg-coral/25 text-navy border border-coral",
    none: "bg-slate/15 text-slate border border-slate/30",
  };
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${styles[confidence] ?? styles.none}`}>
      {confidence}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const isAlert = ["failed_delivery", "quarantined", "cancelled", "rejected"].includes(status);
  const isActive = ["approved", "in_transit", "return_in_transit", "ordered"].includes(status);
  const cls = isAlert
    ? "bg-coral/30 text-navy border border-coral"
    : isActive
      ? "bg-lilac text-navy border border-lavender"
      : "bg-navy text-ivory";
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${cls}`}>
      {status}
    </span>
  );
}
