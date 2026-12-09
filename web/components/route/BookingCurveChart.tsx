"use client";

/**
 * Booking curve: typical fare by days before departure (Recharts).
 *
 * - One series: the 7-day average of daily median fares (`smoothed`), the same
 *   curve the best window is defined on. Thin days (n < 30) are gaps, not
 *   interpolated.
 * - X runs 49 -> 1 so time flows left to right towards departure.
 * - Y starts at 0, so the rise is shown at its true proportion.
 * - Best window: a light green wash with a text label (colour never alone).
 * - "You are here": a vertical rule + dot when the user enters days left.
 * - Crosshair tooltip; arrow keys move it (accessibilityLayer). The same
 *   numbers are in the "See the numbers" table under the chart.
 *
 * Loaded lazily from BookingCurve.tsx (next/dynamic, ssr: false).
 */
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from "recharts";

import type { CurveDatum } from "@/lib/advice";
import { count, rupees } from "@/lib/format";

// Design tokens (app/globals.css). SVG attributes need literal values.
const BRAND = "#0B4F8A";
const GOOD = "#1E8E3E";
const INK = "#202124";
const MUTED = "#5F6368";
const DIVIDER = "#DADCE0";
const GRID = "#E8EAED";

const X_TICKS = [49, 42, 35, 28, 21, 14, 7, 1];

export default function BookingCurveChart({
  curve,
  bestWindow,
  showBestWindow,
  here,
  height,
}: {
  curve: CurveDatum[];
  bestWindow: { from_day: number; to_day: number };
  /** false when booking early did not save: a green "best" band would mislead. */
  showBestWindow: boolean;
  here: number | null;
  height: number;
}) {
  const values = curve.flatMap((p) => (p.smoothed === null ? [] : [p.smoothed]));
  const yTicks = niceTicks(Math.max(...values));
  const compact = yTicks.at(-1)! >= 10_000;
  const hereValue = here === null ? null : (curve.find((p) => p.days_left === here)?.smoothed ?? null);

  return (
    <ResponsiveContainer width="100%" height={height} initialDimension={{ width: 358, height }}>
      <LineChart data={curve} margin={{ top: 22, right: 14, bottom: 22, left: 0 }}>
        <CartesianGrid vertical={false} stroke={GRID} />

        {/* ±0.5 day so the band covers whole days (and a 1-day window shows). */}
        {showBestWindow ? (
          <ReferenceArea
            x1={Math.max(1, bestWindow.from_day - 0.5)}
            x2={Math.min(49, bestWindow.to_day + 0.5)}
            fill={GOOD}
            fillOpacity={0.1}
            stroke="none"
            label={{ value: "Best window", position: "insideTop", fill: INK, fontSize: 12, fontWeight: 600 }}
          />
        ) : null}

        <XAxis
          dataKey="days_left"
          type="number"
          domain={[1, 49]}
          reversed
          ticks={X_TICKS}
          interval={0}
          tickLine={false}
          axisLine={{ stroke: DIVIDER }}
          tick={{ fill: MUTED, fontSize: 12 }}
          label={{
            value: "Days before departure",
            position: "insideBottom",
            offset: -16,
            fill: MUTED,
            fontSize: 12,
          }}
        />
        <YAxis
          domain={[0, yTicks.at(-1)!]}
          ticks={yTicks}
          interval={0}
          width={compact ? 44 : 56}
          tickLine={false}
          axisLine={false}
          tick={{ fill: MUTED, fontSize: 12 }}
          tickFormatter={(v: number) => (v === 0 ? "₹0" : compact ? `₹${v / 1000}K` : rupees(v))}
        />

        <Tooltip
          content={(props) => <CurveTooltip {...props} />}
          cursor={{ stroke: MUTED, strokeWidth: 1 }}
          isAnimationActive={false}
        />

        <Line
          dataKey="smoothed"
          name="Typical fare (7-day average)"
          type="monotone"
          stroke={BRAND}
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
          dot={false}
          activeDot={{ r: 5, fill: BRAND, stroke: "#FFFFFF", strokeWidth: 2 }}
          connectNulls={false}
          isAnimationActive={false}
        />

        {here !== null ? (
          <ReferenceLine
            x={here}
            stroke={INK}
            strokeWidth={1.5}
            label={(props: { viewBox?: { x?: number; y?: number } }) => (
              <HereLabel x={props.viewBox?.x ?? 0} y={props.viewBox?.y ?? 0} day={here} />
            )}
          />
        ) : null}
        {here !== null && hereValue !== null ? (
          <ReferenceDot x={here} y={hereValue} r={5} fill={INK} stroke="#FFFFFF" strokeWidth={2} />
        ) : null}
      </LineChart>
    </ResponsiveContainer>
  );
}

/** "You are here" above the plot; anchored so it never runs off either edge. */
function HereLabel({ x, y, day }: { x: number; y: number; day: number }) {
  const anchor = day >= 44 ? "start" : day <= 6 ? "end" : "middle";
  return (
    <text x={x} y={y - 8} textAnchor={anchor} fill={INK} fontSize={12} fontWeight={600}>
      You are here
    </text>
  );
}

function CurveTooltip({ active, payload }: TooltipContentProps) {
  const point = active ? (payload?.[0]?.payload as CurveDatum | undefined) : undefined;
  if (!point) return null;
  const d = point.days_left;
  return (
    <div className="rounded-md border border-divider bg-white px-3 py-2 text-xs text-ink">
      <p className="font-semibold">
        {d} {d === 1 ? "day" : "days"} before departure
      </p>
      {point.smoothed !== null ? (
        <p className="mt-1">
          <span className="text-sm font-semibold tabular-nums">{rupees(point.smoothed)}</span>{" "}
          <span className="text-muted">typical (7-day average)</span>
        </p>
      ) : null}
      {point.sufficient ? (
        <p className="text-muted tabular-nums">
          Median that day {rupees(point.median)} · {count(point.n)} fares
        </p>
      ) : (
        <p className="text-muted">Not enough data ({point.n} fares)</p>
      )}
    </div>
  );
}

/** Clean y ticks from 0: about 4 steps of 1/2/2.5/5 x 10^k. */
function niceTicks(max: number): number[] {
  const steps = [500, 1000, 2000, 2500, 5000, 10_000, 20_000, 25_000, 50_000];
  const step = steps.find((s) => max / s <= 4) ?? 50_000;
  const top = Math.ceil((max * 1.05) / step) * step;
  return Array.from({ length: top / step + 1 }, (_, i) => i * step);
}
