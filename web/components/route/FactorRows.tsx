import { Disclosure, NotEnoughData, Row, RowList, Section, StatusTag } from "@/components/ui";
import { count, hours, pct, rupees, signedPct } from "@/lib/format";
import type { DayOfWeekRow, DepartureRow, StopsRow } from "@/lib/schema";

/**
 * Departure time, stops and day of week: one answer row each, details folded
 * away. Every comparison is within this route + class (SPEC 7).
 */
export function FactorRows({
  departures,
  stops,
  days,
}: {
  departures: DepartureRow[];
  stops: StopsRow[];
  days: DayOfWeekRow[];
}) {
  return (
    <Section id="more-ways" title="More ways to save" subtitle="Typical (median) fares on this route and class">
      <RowList>
        <DepartureRowView rows={departures} />
        <StopsRowView rows={stops} />
        <DayOfWeekRowView rows={days} />
      </RowList>
    </Section>
  );
}

/** "Morning (08:01-12:00)" -> "Morning". */
const shortLabel = (label: string) => label.split(" (")[0];

function RowLabel({ children }: { children: string }) {
  return <p className="text-sm text-muted">{children}</p>;
}

// ---- departure time ---------------------------------------------------------

function DepartureRowView({ rows }: { rows: DepartureRow[] }) {
  const ranked = rows.filter((r) => r.sufficient);
  const best = ranked.find((r) => r.rank === 1);
  const worst = ranked.reduce<(typeof ranked)[number] | undefined>(
    (w, r) => (!w || r.rank > w.rank ? r : w),
    undefined,
  );

  return (
    <Row>
      <RowLabel>Departure time</RowLabel>
      {best ? (
        <>
          <p className="mt-0.5 font-semibold">{best.label} is cheapest</p>
          <p className="text-sm">
            Typical fare <span className="tabular-nums">{rupees(best.median)}</span>
            {worst && worst !== best
              ? `. ${shortLabel(worst.label)} flights cost ${pct(worst.vs_best_pct)} more.`
              : null}
          </p>
        </>
      ) : (
        <NotEnoughData n={rows.reduce((s, r) => s + r.n, 0)} />
      )}
      <Disclosure summary="All departure times" className="mt-1">
        <ul className="divide-y divide-divider text-sm">
          {rows.map((r) => (
            <li key={r.bucket} className="flex items-center justify-between gap-3 py-2">
              <span className="min-w-0">
                <span className="block">{r.label}</span>
                {r.sufficient && r.rank === 1 ? <StatusTag tone="good">Cheapest</StatusTag> : null}
                {r.sufficient && worst && r === worst && r !== best ? (
                  <StatusTag tone="bad">Most expensive</StatusTag>
                ) : null}
              </span>
              {r.sufficient ? (
                <span className="shrink-0 text-right tabular-nums">
                  <span className="block font-semibold">{rupees(r.median)}</span>
                  <span className="block text-xs text-muted">
                    {r.rank === 1 ? `${count(r.n)} fares` : `${signedPct(r.vs_best_pct)} · ${count(r.n)} fares`}
                  </span>
                </span>
              ) : (
                <NotEnoughData n={r.n} />
              )}
            </li>
          ))}
        </ul>
      </Disclosure>
    </Row>
  );
}

// ---- stops ------------------------------------------------------------------

function StopsRowView({ rows }: { rows: StopsRow[] }) {
  const sufficient = rows.filter((r) => r.sufficient);
  const cheapest = sufficient.reduce<(typeof sufficient)[number] | undefined>(
    (c, r) => (!c || r.median < c.median ? r : c),
    undefined,
  );

  return (
    <Row>
      <RowLabel>Stops</RowLabel>
      {cheapest ? (
        <p className="mt-0.5 font-semibold">{cheapest.label} is cheapest</p>
      ) : (
        <NotEnoughData n={rows.reduce((s, r) => s + r.n, 0)} />
      )}
      <ul className="mt-2 divide-y divide-divider text-sm">
        {rows.map((r) => (
          <li key={r.stops} className="flex items-center justify-between gap-3 py-2">
            <span className="min-w-0">
              <span className="block">{r.label}</span>
              {r.sufficient ? (
                <span className="block text-xs text-muted tabular-nums">
                  {hours(r.median_hours)} trip · {rupees(r.median_per_hour)} per hour
                  <br />
                  {count(r.n)} fares
                </span>
              ) : null}
            </span>
            {r.sufficient ? (
              <span className="shrink-0 text-right">
                <span className="block font-semibold tabular-nums">{rupees(r.median)}</span>
                {r.vs_nonstop_pct !== null ? (
                  <span className="block text-xs text-muted">
                    <span className="tabular-nums">{signedPct(r.vs_nonstop_pct)}</span> vs non-stop
                  </span>
                ) : null}
              </span>
            ) : (
              <NotEnoughData n={r.n} />
            )}
          </li>
        ))}
      </ul>
      <p className="mt-1 text-xs leading-relaxed text-muted">
        Per hour = typical fare ÷ typical trip length. A cheaper ticket per hour can still be a
        much longer trip.
      </p>
    </Row>
  );
}

// ---- day of week ------------------------------------------------------------

function DayOfWeekRowView({ rows }: { rows: DayOfWeekRow[] }) {
  const ranked = rows.filter((r) => r.sufficient);
  const best = ranked.find((r) => r.rank === 1);
  const worst = ranked.reduce<(typeof ranked)[number] | undefined>(
    (w, r) => (!w || r.rank > w.rank ? r : w),
    undefined,
  );

  return (
    <Row>
      <RowLabel>Day you fly</RowLabel>
      {best ? (
        <>
          <p className="mt-0.5 font-semibold">{best.day} is the cheapest day to fly</p>
          <p className="text-sm">
            {signedPct(best.vs_week_avg_pct, 1)} vs a typical day that week
            {worst && worst !== best
              ? `; ${worst.day} is ${signedPct(worst.vs_week_avg_pct, 1)}.`
              : "."}
          </p>
        </>
      ) : (
        <NotEnoughData n={rows.reduce((s, r) => s + r.n, 0)} />
      )}
      <Disclosure summary="All days" className="mt-1">
        <ul className="divide-y divide-divider text-sm">
          {rows.map((r) => (
            <li key={r.day} className="flex items-center justify-between gap-3 py-2">
              <span className="min-w-0">
                <span className="block">{r.day}</span>
                {r.sufficient && r.rank === 1 ? <StatusTag tone="good">Cheapest</StatusTag> : null}
                {r.sufficient && worst && r === worst && r !== best ? (
                  <StatusTag tone="bad">Most expensive</StatusTag>
                ) : null}
              </span>
              {r.sufficient ? (
                <span className="shrink-0 text-right tabular-nums">
                  <span className="block font-semibold">{signedPct(r.vs_week_avg_pct, 1)}</span>
                  <span className="block text-xs text-muted">
                    {r.n_dates} dates · {count(r.n)} fares
                  </span>
                </span>
              ) : (
                <span className="text-sm text-muted">Not enough data ({r.n_dates} dates)</span>
              )}
            </li>
          ))}
        </ul>
        <p className="mt-1 text-xs leading-relaxed text-muted">
          % above or below a typical day in the same week, so the booking-window effect is
          removed.
        </p>
      </Disclosure>
    </Row>
  );
}
