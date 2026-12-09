import { Disclosure } from "@/components/ui";
import { cabinLabel, count, date } from "@/lib/format";
import type { RouteFile } from "@/lib/schema";

/**
 * "How we know": the method in plain words, then the route's own caveats
 * (written by the exporter, so they are specific to this route + class).
 * The method steps mirror analysis/sql/30_booking_curve.sql.
 */
export function HowWeKnow({ data }: { data: RouteFile }) {
  const { meta, route, summary, caveats } = data;

  return (
    <section aria-label="How we know" className="mt-8 rounded-lg bg-row px-4 py-1">
      <Disclosure summary={<span className="text-base">How we know</span>}>
        <div className="space-y-4 pb-3 text-sm leading-relaxed">
          <p>
            Based on {count(summary.sample_size)} one-way {cabinLabel(route.cabin_class).toLowerCase()} fares
            from {route.from_city} to {route.to_city}, seen on {date(meta.scraped_on)} for flights between{" "}
            {date(meta.travel_dates.from)} and {date(meta.travel_dates.to)}.
          </p>

          <div>
            <h3 className="font-semibold">Method</h3>
            <ol className="mt-1 list-decimal space-y-1 pl-5">
              <li>
                For each number of days before departure we take the median fare (the middle one),
                so a few very expensive tickets can&apos;t skew it.
              </li>
              <li>
                We average those medians over 7 days, so every day of the week counts equally.
              </li>
              <li>
                The best window is the run of days, 4 or more days ahead, where that average is
                within 10% of its lowest point.
              </li>
              <li>
                Savings compare the median fare inside the best window with the median fare in the
                last 3 days before departure.
              </li>
              <li>
                Any group with fewer than {meta.min_sample} fares is shown as &ldquo;not enough
                data&rdquo; instead of a number.
              </li>
              <li>
                &ldquo;Waiting is likely to cost more&rdquo; uses the same curve: it compares the
                typical fare at your days left with the days still ahead, using the same 10% rule.
              </li>
            </ol>
          </div>

          <div>
            <h3 className="font-semibold">Confidence</h3>
            <p className="mt-1">{summary.confidence_note}</p>
          </div>

          <div>
            <h3 className="font-semibold">Caveats</h3>
            <ul className="mt-1 list-disc space-y-1 pl-5">
              {caveats.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
          </div>

          <p className="text-xs text-muted">Source: {meta.source}.</p>
        </div>
      </Disclosure>
    </section>
  );
}
