import { StatusTag } from "@/components/ui";
import { aboutRupees, count, dayRange, pct, rupees } from "@/lib/format";
import type { Summary } from "@/lib/schema";

const CONFIDENCE_LABEL = { high: "High", medium: "Medium", low: "Low" } as const;

/**
 * The answer, first: best booking window + savings vs the last 3 days,
 * with sample size and confidence. Big numbers use proportional figures.
 *
 * Savings can be negative (confidence "low"): on 3 business routes the last
 * 3 days were cheaper. Then we say so plainly instead of "Save ₹-3,615".
 */
export function AnswerCard({ summary }: { summary: Summary }) {
  const w = summary.best_window;
  const windowText = dayRange(w.from_day, w.to_day);
  const saves = summary.savings_rupees > 0;

  return (
    <section
      aria-labelledby="answer-title"
      className="relative -mt-3 rounded-lg border border-divider bg-white p-4"
    >
      <p className="text-sm text-muted">Best time to book</p>

      {saves ? (
        <>
          <h2 id="answer-title" className="mt-1 text-3xl leading-tight font-bold">
            Book {windowText} ahead
          </h2>
          {/* 20px bold: large text, so green passes AA (4.2:1 >= 3:1). */}
          <p className="mt-2 text-xl leading-snug font-bold text-good">
            Save about {aboutRupees(summary.savings_rupees)} ({pct(summary.savings_pct)})
          </p>
          <p className="text-base">vs booking in the last 3 days</p>
        </>
      ) : (
        <>
          <h2 id="answer-title" className="mt-1 text-2xl leading-tight font-bold">
            Booking early didn&apos;t save money here
          </h2>
          <p className="mt-2 text-base leading-snug">
            {`Fares in the last 3 days were about ${aboutRupees(-summary.savings_rupees)} (${pct(-summary.savings_pct)}) `}
            <strong>lower</strong> than {windowText} ahead.
          </p>
        </>
      )}

      <dl className="mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-md bg-divider">
        <div className="flex flex-col justify-between gap-1 bg-row px-3 py-2">
          <dt className="text-xs text-muted">Typical fare, {windowText} ahead</dt>
          <dd className="text-lg font-semibold">{rupees(summary.median_fare_best)}</dd>
        </div>
        <div className="flex flex-col justify-between gap-1 bg-row px-3 py-2">
          <dt className="text-xs text-muted">Typical fare, last 3 days</dt>
          <dd className="text-lg font-semibold">{rupees(summary.median_fare_last_minute)}</dd>
        </div>
      </dl>

      <div className="mt-4 border-t border-divider pt-3">
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
          <StatusTag tone="neutral">{CONFIDENCE_LABEL[summary.confidence]} confidence</StatusTag>
          <span className="text-muted">Based on {count(summary.sample_size)} fares</span>
        </p>
        <p className="mt-2 text-sm leading-relaxed text-muted">{summary.confidence_note}</p>
      </div>
    </section>
  );
}
