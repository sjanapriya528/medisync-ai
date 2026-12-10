import type { CurrencyMode } from "../api/types";

const USD_TO_INR = 84.0;

export function formatCurrency(amountUsd: number, currency: CurrencyMode): string {
  if (currency === "INR") {
    const inr = amountUsd * USD_TO_INR;
    return `₹${inr.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
  }
  return `$${amountUsd.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function formatShortDate(iso: string): string {
  return iso.slice(0, 10);
}
