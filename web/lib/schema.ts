/**
 * zod mirror of the JSON data contract (SPEC section 10).
 *
 * Source of truth: analysis/schemas/data_contract.schema.json. This file must
 * stay in step with it, the exporter (analysis/src/export_json.py) and the
 * pytest schema test (analysis/tests/test_export.py).
 *
 * How the JSON Schema maps to zod:
 *   additionalProperties: false      -> z.strictObject (an unknown field fails)
 *   if sufficient then ... else ...  -> z.discriminatedUnion("sufficient", ...)
 *
 * The discriminated unions matter for the UI, not just validation: after
 * `if (cell.sufficient)` TypeScript knows `cell.median` is a number, and in the
 * else branch it is `null`. So the minimum-sample rule (SPEC 7: n < 30 shows
 * "not enough data") is enforced by the type checker, not by memory.
 *
 * Imported only by server code (lib/data.ts) and scripts/validate-data.mjs,
 * so zod never ships to the browser. Client components use `import type`.
 */
import { z } from "zod";

// ---- shared building blocks ($defs at the bottom of the JSON Schema) --------

const MIN_SAMPLE = 30;

const cabinClass = z.enum(["economy", "business"]);
const cityCode = z.string().regex(/^[A-Z]{3}$/);
const count = z.number().int().min(0);
const rupees = z.number().int().min(0);
const nonEmpty = z.string().min(1);
/** A cell with enough fares (n >= 30). */
const nSufficient = z.number().int().min(MIN_SAMPLE);
/** A thin cell (n <= 29): it keeps n, its statistics are null. */
const nThin = z.number().int().min(0).max(MIN_SAMPLE - 1);

const meta = z.strictObject({
  schema_version: z.literal(1),
  source: nonEmpty,
  scraped_on: z.iso.date(),
  travel_dates: z.strictObject({ from: z.iso.date(), to: z.iso.date() }),
  min_sample: z.literal(MIN_SAMPLE),
});

/** Days-left range; never overlaps the last-minute baseline (days 1-3). */
const bestWindow = z.strictObject({
  from_day: z.number().int().min(4).max(49),
  to_day: z.number().int().min(4).max(49),
});

const confidence = z.enum(["high", "medium", "low"]);

// ---- routes.json ------------------------------------------------------------

const routeClass = z.discriminatedUnion("available", [
  z.strictObject({
    cabin_class: cabinClass,
    available: z.literal(true),
    sample_size: count,
    file: z.string().regex(/^route\/[A-Z]{3}-[A-Z]{3}-(economy|business)\.json$/),
    best_window: bestWindow,
    savings_rupees: z.number().int(),
    savings_pct: z.number(),
    confidence,
    reason: z.null(),
  }),
  z.strictObject({
    cabin_class: cabinClass,
    available: z.literal(false),
    sample_size: count,
    file: z.null(),
    best_window: z.null(),
    savings_rupees: z.null(),
    savings_pct: z.null(),
    confidence: z.null(),
    reason: nonEmpty,
  }),
]);

export const routesFileSchema = z.strictObject({
  meta,
  cities: z.array(z.strictObject({ code: cityCode, name: nonEmpty })).min(2),
  routes: z
    .array(
      z.strictObject({
        from: cityCode,
        to: cityCode,
        from_city: z.string(),
        to_city: z.string(),
        classes: z.array(routeClass).length(2),
      }),
    )
    .min(1),
});

// ---- route/{FROM}-{TO}-{class}.json -----------------------------------------

const summary = z.strictObject({
  best_window: bestWindow,
  median_fare_best: rupees,
  median_fare_last_minute: rupees,
  // Negative only when confidence is "low" (booking early did not save money).
  savings_rupees: z.number().int(),
  savings_pct: z.number(),
  confidence,
  confidence_note: nonEmpty,
  sample_size: nSufficient,
  n_best: nSufficient,
  n_last_minute: nSufficient,
});

/** fare_cell: sufficient <=> n >= 30; a thin cell has null median/p25/p75. */
const fareStats = { median: rupees, p25: rupees, p75: rupees };
const noFareStats = { median: z.null(), p25: z.null(), p75: z.null() };

const curvePoint = z.discriminatedUnion("sufficient", [
  z.strictObject({
    days_left: z.number().int().min(1).max(49),
    n: nSufficient,
    sufficient: z.literal(true),
    ...fareStats,
    // 7-day centred mean of daily medians (analysis/sql/30_booking_curve.sql).
    smoothed: rupees.nullable(),
    in_best_window: z.boolean(),
  }),
  z.strictObject({
    days_left: z.number().int().min(1).max(49),
    n: nThin,
    sufficient: z.literal(false),
    ...noFareStats,
    smoothed: rupees.nullable(),
    in_best_window: z.boolean(),
  }),
]);

const airlineTag = z.enum(["Usually cheapest", "Premium"]);

const airlineRow = z.discriminatedUnion("sufficient", [
  z.strictObject({
    airline: nonEmpty,
    n: nSufficient,
    sufficient: z.literal(true),
    ...fareStats,
    rank: z.number().int().min(1),
    vs_cheapest_pct: z.number().min(0).nullable(),
    tag: airlineTag.nullable(),
  }),
  z.strictObject({
    airline: nonEmpty,
    n: nThin,
    sufficient: z.literal(false),
    ...noFareStats,
    rank: z.null(),
    vs_cheapest_pct: z.null(),
    tag: z.null(),
  }),
]);

const departureBucket = z.enum([
  "Late_Night",
  "Early_Morning",
  "Morning",
  "Afternoon",
  "Evening",
  "Night",
]);

const departureRow = z.discriminatedUnion("sufficient", [
  z.strictObject({
    bucket: departureBucket,
    label: nonEmpty,
    n: nSufficient,
    sufficient: z.literal(true),
    ...fareStats,
    rank: z.number().int().min(1),
    vs_best_pct: z.number().min(0),
  }),
  z.strictObject({
    bucket: departureBucket,
    label: nonEmpty,
    n: nThin,
    sufficient: z.literal(false),
    ...noFareStats,
    rank: z.null(),
    vs_best_pct: z.null(),
  }),
]);

const stopsRow = z
  .discriminatedUnion("sufficient", [
    z.strictObject({
      stops: z.literal([0, 1, 2]),
      label: nonEmpty,
      n: nSufficient,
      sufficient: z.literal(true),
      ...fareStats,
      median_hours: z.number().positive(),
      median_per_hour: rupees,
      // null for non-stop itself and whenever the non-stop cell is thin.
      vs_nonstop_pct: z.number().nullable(),
    }),
    z.strictObject({
      stops: z.literal([0, 1, 2]),
      label: nonEmpty,
      n: nThin,
      sufficient: z.literal(false),
      ...noFareStats,
      median_hours: z.null(),
      median_per_hour: z.null(),
      vs_nonstop_pct: z.null(),
    }),
  ])
  .refine((row) => row.stops !== 0 || row.vs_nonstop_pct === null, {
    message: "vs_nonstop_pct must be null for the non-stop row",
  });

const weekday = z.enum([
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
]);

/** Sufficient = at least 4 travel dates, each with 30+ fares. */
const dayOfWeekRow = z.discriminatedUnion("sufficient", [
  z.strictObject({
    day: weekday,
    n: count,
    n_dates: z.number().int().min(4),
    sufficient: z.literal(true),
    vs_week_avg_pct: z.number(),
    rank: z.number().int().min(1).max(7),
  }),
  z.strictObject({
    day: weekday,
    n: count,
    n_dates: z.number().int().min(0).max(3),
    sufficient: z.literal(false),
    vs_week_avg_pct: z.null(),
    rank: z.null(),
  }),
]);

export const routeFileSchema = z.strictObject({
  meta,
  route: z.strictObject({
    from: cityCode,
    to: cityCode,
    from_city: z.string(),
    to_city: z.string(),
    cabin_class: cabinClass,
  }),
  summary,
  curve: z.array(curvePoint).length(49),
  airlines: z.array(airlineRow).min(1),
  departure_times: z.array(departureRow).length(6),
  stops: z.array(stopsRow).length(3),
  days_of_week: z.array(dayOfWeekRow).length(7),
  caveats: z.array(nonEmpty).min(1),
});

// ---- insights.json ----------------------------------------------------------

export const insightsFileSchema = z.strictObject({
  meta,
  insights: z
    .array(
      z.strictObject({
        id: z.string().regex(/^[a-z0-9_]+$/),
        headline: nonEmpty,
        detail: z.string().regex(/[0-9]/), // every finding carries a number
        stat: z.strictObject({
          value: z.number(),
          unit: z.enum(["%", "₹", "days", "routes"]),
          label: nonEmpty,
        }),
        cabin_class: z.enum(["economy", "business", "both"]),
        routes_with_finding: count,
        routes_total: z.number().int().min(1),
        sample_size: nSufficient,
        source: z.string().regex(/^analysis\//),
      }),
    )
    .min(3)
    .max(5),
});

// ---- model.json -------------------------------------------------------------

const effect = z
  .discriminatedUnion("sufficient", [
    z.strictObject({
      level: nonEmpty,
      label: nonEmpty,
      is_baseline: z.boolean(),
      n: nSufficient,
      sufficient: z.literal(true),
      pct: z.number().gt(-100),
      ci_low: z.number().gt(-100),
      ci_high: z.number(),
      rupees: z.number().int(),
      significant: z.boolean(),
      spec_range: z.tuple([z.number(), z.number()]).nullable(),
    }),
    z.strictObject({
      level: nonEmpty,
      label: nonEmpty,
      is_baseline: z.boolean(),
      n: nThin,
      sufficient: z.literal(false),
      pct: z.null(),
      ci_low: z.null(),
      ci_high: z.null(),
      rupees: z.null(),
      significant: z.literal(false),
      spec_range: z.tuple([z.number(), z.number()]).nullable(),
    }),
  ])
  .refine(
    (e) => !e.is_baseline || (e.pct === 0 && e.rupees === 0 && !e.significant),
    { message: "a baseline level has pct 0, rupees 0 and is not significant" },
  );

export const modelFileSchema = z.strictObject({
  meta,
  method: z.array(nonEmpty).min(1),
  models: z
    .array(
      z.strictObject({
        id: cabinClass,
        cabin_class: cabinClass,
        n: nSufficient,
        r2: z.number().min(0).max(1),
        holdout_r2: z.number().max(1),
        median_abs_pct_error: z.number().min(0),
        median_fare: rupees,
        factors: z
          .array(
            z.strictObject({
              factor: z.enum([
                "days_left",
                "airline",
                "stops",
                "departure_time",
                "weekday",
                "route",
              ]),
              title: nonEmpty,
              baseline_label: nonEmpty,
              note: z.string().nullable(),
              effects: z.array(effect).min(2),
            }),
          )
          .min(1),
      }),
    )
    .min(1),
  class_gap: z.strictObject({
    label: z.string(),
    pct: z.number(),
    ci_low: z.number(),
    ci_high: z.number(),
    times: z.number().positive(),
    times_low: z.number().positive(),
    times_high: z.number().positive(),
    rupees_at_economy_median: z.number().int(),
    economy_median_fare: rupees,
    n: nSufficient,
    note: z.string(),
  }),
  caveats: z.array(nonEmpty).min(1),
});

// ---- inferred types (what the UI works with) --------------------------------

export type CabinClass = z.infer<typeof cabinClass>;
export type Confidence = z.infer<typeof confidence>;
export type Meta = z.infer<typeof meta>;
export type RoutesFile = z.infer<typeof routesFileSchema>;
export type RouteClass = z.infer<typeof routeClass>;
export type RouteFile = z.infer<typeof routeFileSchema>;
export type Summary = RouteFile["summary"];
export type CurvePoint = z.infer<typeof curvePoint>;
export type AirlineRow = z.infer<typeof airlineRow>;
export type DepartureRow = z.infer<typeof departureRow>;
export type StopsRow = z.infer<typeof stopsRow>;
export type DayOfWeekRow = z.infer<typeof dayOfWeekRow>;
export type InsightsFile = z.infer<typeof insightsFileSchema>;
export type Insight = InsightsFile["insights"][number];
export type ModelFile = z.infer<typeof modelFileSchema>;
