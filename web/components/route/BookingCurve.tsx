"use client";

import dynamic from "next/dynamic";
import { useId, useState } from "react";

import { Skeleton, StatusTag, type Tone } from "@/components/ui";
import { daysLeftVerdict, MAX_DAYS, parseDaysLeft, type CurveDatum, type Verdict } from "@/lib/advice";
import { aboutRupees, dayRange, pct } from "@/lib/format";

export const CHART_HEIGHT = 260;

// Recharts is the largest dependency in the app. Loading it in its own chunk
// lets the answer card and rows render and respond first; the skeleton has
// the chart's exact height, so nothing jumps when it arrives.
const BookingCurveChart = dynamic(() => import("./BookingCurveChart"), {
  ssr: false,
  loading: () => <Skeleton className="h-65 w-full" />,
});

type BestWindow = { from_day: number; to_day: number };

/** Days-left input + "is waiting likely to cost more?" + the booking curve chart. */
export function BookingCurve({
  curve,
  bestWindow,
  lastMinute,
  saves,
}: {
  curve: CurveDatum[];
  bestWindow: BestWindow;
  lastMinute: number;
  /** false when booking early did not save money (low confidence). */
  saves: boolean;
}) {
  const inputId = useId();
  const [raw, setRaw] = useState("");
  const parsed = parseDaysLeft(raw);
  const daysLeft = parsed?.ok ? parsed.value : null;
  const verdict =
    daysLeft !== null ? daysLeftVerdict(daysLeft, curve, { median_fare_last_minute: lastMinute }) : null;
  const here = daysLeft !== null && daysLeft <= MAX_DAYS ? daysLeft : null;

  return (
    <>
      <div className="rounded-lg bg-row p-4">
        <label htmlFor={inputId} className="text-sm font-semibold">
          How many days until your flight?
        </label>
        <div className="mt-2 flex items-center gap-3">
          <input
            id={inputId}
            type="text"
            inputMode="numeric"
            pattern="[0-9]*"
            autoComplete="off"
            maxLength={3}
            placeholder="e.g. 12"
            value={raw}
            onChange={(e) => setRaw(e.target.value)}
            aria-describedby={`${inputId}-help`}
            aria-invalid={parsed?.ok === false}
            className="h-12 w-24 rounded-md border border-divider bg-white px-3 text-lg tabular-nums"
          />
          <span id={`${inputId}-help`} className="text-sm text-muted">
            Optional. Marks where you are on the chart.
          </span>
        </div>

        {/* Announced to screen readers when it changes. */}
        <div aria-live="polite">
          {parsed?.ok === false ? (
            <p className="mt-3 text-sm">Enter a whole number of days, like 12.</p>
          ) : verdict ? (
            <VerdictView verdict={verdict} best={bestWindow} saves={saves} />
          ) : null}
        </div>
      </div>

      <figure className="mt-4" aria-labelledby="curve-title">
        <p className="text-xs text-muted">Typical fare (₹), one way</p>
        <div className="h-65">
          <BookingCurveChart
            curve={curve}
            bestWindow={bestWindow}
            showBestWindow={saves}
            here={here}
            height={CHART_HEIGHT}
          />
        </div>
      </figure>
    </>
  );
}

function VerdictView({ verdict: v, best, saves }: { verdict: Verdict; best: BestWindow; saves: boolean }) {
  const inWindow = (d: number) => d >= best.from_day && d <= best.to_day;
  let tone: Tone = "neutral";
  let tag: string;
  let text: string;

  switch (v.kind) {
    case "wait":
      tone = "good";
      tag = "Waiting could save";
      text =
        `Fares were typically lowest about ${v.lowerDay} ${v.lowerDay === 1 ? "day" : "days"} before departure: ` +
        `around ${aboutRupees(v.lower)}, vs ${aboutRupees(v.now)} at ${v.daysLeft} days (${pct(v.savePct)} less).` +
        (saves && best.to_day < v.daysLeft ? ` Aim to book ${dayRange(best.from_day, best.to_day)} ahead.` : "");
      break;
    case "book_now":
      tone = "rise";
      tag = "Waiting is likely to cost more";
      text =
        (v.laterWhen === "last_3_days"
          ? `The typical fare goes from about ${aboutRupees(v.now)} now to ${aboutRupees(v.later)} in the last 3 days (+${pct(v.risePct)}).`
          : `In the days left, the typical fare rises to about ${aboutRupees(v.later)}, from ${aboutRupees(v.now)} now (+${pct(v.risePct)}).`) +
        (saves && inWindow(v.daysLeft) ? " You're inside the best window, so now is a good time to book." : "");
      break;
    case "steady":
      tag = "Little change expected";
      text = `From now until departure the typical fare stays within about 10% of ${aboutRupees(v.now)}, so waiting is unlikely to cost or save much.`;
      break;
    case "last_day":
      tag = "Last day";
      text = `This is the last day before departure, so there is no later day to wait for. The typical fare was about ${aboutRupees(v.now)}.`;
      break;
    case "nothing_later":
      tag = "Not enough data";
      text = "The days between now and departure have fewer than 30 fares each, so we can't compare.";
      break;
    case "no_data":
      tag = "Not enough data";
      text = `Only ${v.n} ${v.n === 1 ? "fare" : "fares"} for flights ${v.daysLeft} days away (we need 30), so we can't say.`;
      break;
    case "out_of_range":
      tag = "Beyond our data";
      text =
        `Our fares go up to ${MAX_DAYS} days before departure.` +
        (saves ? ` On this route the cheapest time was ${dayRange(best.from_day, best.to_day)} ahead.` : "");
      break;
  }

  return (
    <div className="mt-3">
      <StatusTag tone={tone}>{tag}</StatusTag>
      <p className="mt-2 text-sm leading-relaxed">{text}</p>
    </div>
  );
}
