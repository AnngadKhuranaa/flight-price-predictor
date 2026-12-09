/**
 * "You are here" advice: given how many days are left before the flight,
 * is waiting likely to cost more?
 *
 * It reuses the analysis's own definitions so the app cannot disagree with it
 * (analysis/sql/30_booking_curve.sql):
 *   - "typical fare" on day d = the curve's `smoothed` value (7-day centred
 *     mean of daily medians, which cancels the weekday effect);
 *   - "near" = within 10%, the same tolerance that defines the best window.
 *
 * Rule, for a traveller d days before departure:
 *   1. If some later day (fewer days left) was typically MORE than 10% cheaper
 *      than today, waiting could save                                -> "wait"
 *   2. Otherwise, if the last 3 days were typically more than 10% dearer than
 *      today (the same last-minute median as the answer card), waiting is
 *      likely to cost more                                           -> "book_now"
 *   3. Otherwise fares stay within about 10% either way              -> "steady"
 * Thin days (n < 30) have no smoothed value and are never used; if day d
 * itself is thin, we say "not enough data" rather than guess.
 *
 * Caveat (shown in "How we know"): the curve compares different travel dates
 * seen on one scrape day, not one ticket tracked over time, so this is "what
 * fares for flights that far away typically looked like", not a forecast.
 */
import type { CurvePoint, Summary } from "./schema";

/** Same as best_window_tolerance in analysis/sql/30_booking_curve.sql. */
export const NEAR_TOLERANCE = 0.1;
export const MAX_DAYS = 49;

/** Pick that keeps a union a union, so `sufficient` still narrows `median`. */
type DistributivePick<T, K extends keyof T> = T extends unknown ? Pick<T, K> : never;

/** The fields of a curve point the client needs (keeps page props small). */
export type CurveDatum = DistributivePick<CurvePoint, "days_left" | "n" | "sufficient" | "median" | "smoothed">;

export function toCurveData(curve: CurvePoint[]): CurveDatum[] {
  return curve.map((p) =>
    p.sufficient
      ? { days_left: p.days_left, n: p.n, sufficient: true, median: p.median, smoothed: p.smoothed }
      : { days_left: p.days_left, n: p.n, sufficient: false, median: null, smoothed: p.smoothed },
  );
}

export type Verdict =
  | { kind: "out_of_range"; daysLeft: number }
  | { kind: "no_data"; daysLeft: number; n: number }
  | { kind: "last_day"; daysLeft: number; now: number }
  | { kind: "nothing_later"; daysLeft: number; now: number }
  | {
      kind: "wait";
      daysLeft: number;
      now: number;
      lower: number;
      lowerDay: number;
      savePct: number;
    }
  | {
      kind: "book_now";
      daysLeft: number;
      now: number;
      later: number;
      /** What `later` refers to, for the sentence. */
      laterWhen: "last_3_days" | "remaining_days";
      risePct: number;
    }
  | { kind: "steady"; daysLeft: number; now: number };

export function daysLeftVerdict(
  daysLeft: number,
  curve: CurveDatum[],
  summary: Pick<Summary, "median_fare_last_minute">,
): Verdict {
  if (daysLeft > MAX_DAYS) return { kind: "out_of_range", daysLeft };

  const today = curve.find((p) => p.days_left === daysLeft);
  if (!today || today.smoothed === null) {
    return { kind: "no_data", daysLeft, n: today?.n ?? 0 };
  }
  const now = today.smoothed;
  if (daysLeft === 1) return { kind: "last_day", daysLeft, now };

  // Days still ahead if the traveller waits (fewer days left), with data.
  const later = curve.filter(
    (p): p is CurveDatum & { smoothed: number } => p.days_left < daysLeft && p.smoothed !== null,
  );
  if (later.length === 0) return { kind: "nothing_later", daysLeft, now };

  // 1. Is any later day clearly cheaper? (today is not "near" its floor)
  const lowest = later.reduce((a, b) => (b.smoothed < a.smoothed ? b : a));
  if (now > lowest.smoothed * (1 + NEAR_TOLERANCE)) {
    return {
      kind: "wait",
      daysLeft,
      now,
      lower: lowest.smoothed,
      lowerDay: lowest.days_left,
      savePct: ((now - lowest.smoothed) / now) * 100,
    };
  }

  // 2. Does waiting clearly cost more? From day 4 on, compare with the same
  //    last-3-days median the answer card shows; inside the last 3 days,
  //    compare with the dearest remaining day.
  const laterWhen = daysLeft >= 4 ? "last_3_days" : "remaining_days";
  const laterFare =
    laterWhen === "last_3_days"
      ? summary.median_fare_last_minute
      : Math.max(...later.map((p) => p.smoothed));
  if (laterFare > now * (1 + NEAR_TOLERANCE)) {
    return {
      kind: "book_now",
      daysLeft,
      now,
      later: laterFare,
      laterWhen,
      risePct: ((laterFare - now) / now) * 100,
    };
  }

  // 3. Neither: fares stay within ~10% between now and departure.
  return { kind: "steady", daysLeft, now };
}

/** Parses the "days left" input. null = empty (no advice yet). */
export function parseDaysLeft(raw: string): { ok: true; value: number } | { ok: false } | null {
  const trimmed = raw.trim();
  if (trimmed === "") return null;
  if (!/^\d+$/.test(trimmed)) return { ok: false };
  const value = Number(trimmed);
  return value >= 1 ? { ok: true, value } : { ok: false };
}
