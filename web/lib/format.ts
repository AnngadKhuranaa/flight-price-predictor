/**
 * Formatting and URL helpers shared by server and client components.
 * No data loading here, so client components can import it safely.
 */
import type { CabinClass } from "./schema";

const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

/** ₹12,912 (Indian digit grouping: ₹1,23,456). */
export function rupees(value: number): string {
  return `₹${inr.format(value)}`;
}

/** "about ₹8,800": rounded to the nearest ₹100 for sentences that say "about". */
export function aboutRupees(value: number): string {
  return rupees(Math.round(value / 100) * 100);
}

/** 67.8 -> "68%". */
export function pct(value: number): string {
  return `${Math.round(value)}%`;
}

/** Signed percentage with a true minus sign: +46%, −5.7%. */
export function signedPct(value: number, decimals = 0): string {
  const rounded = Number(value.toFixed(decimals));
  if (rounded === 0) return `0%`;
  const sign = rounded > 0 ? "+" : "−";
  return `${sign}${Math.abs(rounded).toFixed(decimals)}%`;
}

/** 9982 -> "9,982". */
export function count(value: number): string {
  return inr.format(value);
}

/** "24–49 days" (en dash), or "24 days" for a one-day window. */
export function dayRange(from: number, to: number): string {
  return from === to ? `${from} days` : `${from}–${to} days`;
}

/** 2.17 hours -> "2h 10m". */
export function hours(value: number): string {
  const h = Math.floor(value);
  const m = Math.round((value - h) * 60);
  if (m === 60) return `${h + 1}h`;
  return m === 0 ? `${h}h` : `${h}h ${m}m`;
}

/** "2022-02-10" -> "10 Feb 2022" (dates in the data are plain calendar dates). */
export function date(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  const month = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1];
  return `${d} ${month} ${y}`;
}

/** ["Bangalore", "Chennai", "Mumbai"] -> "Bangalore, Chennai and Mumbai". */
export function listNames(names: string[]): string {
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names.join("");
}

export function cabinLabel(cabin: CabinClass): string {
  return cabin === "economy" ? "Economy" : "Business";
}

/** URL of the Route advice screen. Codes stay upper case, like the data files. */
export function routeHref(from: string, to: string, cabin: CabinClass): string {
  return `/route/${from}-${to}/${cabin}/`;
}
