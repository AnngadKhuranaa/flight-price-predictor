import { Disclosure } from "@/components/ui";
import { count, rupees } from "@/lib/format";
import type { CurvePoint } from "@/lib/schema";

/**
 * Table view of the booking curve: every value in the chart, readable
 * without hovering (and by screen readers). Server-rendered, no JS.
 */
export function CurveTable({ curve, saves }: { curve: CurvePoint[]; saves: boolean }) {
  // Green means "saves money"; where booking early did not save, the window
  // is marked in neutral grey instead.
  const dot = saves ? "bg-good" : "bg-neutral";
  // Show the days in the same order as the chart: furthest ahead first.
  const rows = [...curve].sort((a, b) => b.days_left - a.days_left);

  return (
    <Disclosure summary="See the numbers" className="mt-2">
      <p className="mb-2 flex items-center gap-1.5 text-xs text-muted">
        <span aria-hidden="true" className={`size-2 rounded-full ${dot}`} /> Day inside the best window
      </p>
      <table className="w-full text-sm">
        <caption className="sr-only">Typical fare by days before departure</caption>
        <thead>
          <tr className="border-b border-divider text-left text-xs text-muted">
            <th scope="col" className="py-2 font-normal">Days ahead</th>
            <th scope="col" className="py-2 text-right font-normal">7-day average</th>
            <th scope="col" className="py-2 text-right font-normal">Median that day</th>
            <th scope="col" className="py-2 text-right font-normal">Fares</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-divider tabular-nums">
          {rows.map((p) => (
            <tr key={p.days_left}>
              <th scope="row" className="py-1.5 text-left font-normal">
                <span className="inline-flex items-center gap-1.5">
                  {p.days_left}
                  {p.in_best_window ? (
                    <>
                      <span aria-hidden="true" className={`size-2 rounded-full ${dot}`} />
                      <span className="sr-only">(best window)</span>
                    </>
                  ) : null}
                </span>
              </th>
              <td className="py-1.5 text-right">{p.smoothed !== null ? rupees(p.smoothed) : "–"}</td>
              <td className="py-1.5 text-right">
                {p.sufficient ? rupees(p.median) : <span className="text-muted">Not enough data</span>}
              </td>
              <td className="py-1.5 text-right text-muted">{count(p.n)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Disclosure>
  );
}
