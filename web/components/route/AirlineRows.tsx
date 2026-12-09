import { NotEnoughData, Row, RowList, Section, SourceNote, StatusTag } from "@/components/ui";
import { cabinLabel, count, rupees, signedPct } from "@/lib/format";
import type { AirlineRow, CabinClass } from "@/lib/schema";

/** Airlines on this route + class, cheapest first (order comes from the data). */
export function AirlineRows({ airlines, cabin }: { airlines: AirlineRow[]; cabin: CabinClass }) {
  const cheapest = airlines.find((a) => a.sufficient && a.rank === 1);

  return (
    <Section
      id="airlines"
      title={cheapest ? `${cheapest.airline} is usually cheapest here` : "Airlines on this route"}
      subtitle={`Typical (median) one-way ${cabinLabel(cabin).toLowerCase()} fare, all booking days`}
    >
      <RowList label="Airlines">
        {airlines.map((a) => (
          <Row key={a.airline}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-semibold">{a.airline}</p>
                {a.sufficient ? (
                  <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
                    {a.tag ? (
                      <StatusTag tone={a.tag === "Usually cheapest" ? "good" : "rise"}>{a.tag}</StatusTag>
                    ) : null}
                    <span className="text-sm text-muted tabular-nums">{count(a.n)} fares</span>
                  </div>
                ) : null}
              </div>
              <div className="shrink-0 text-right">
                {a.sufficient ? (
                  <>
                    <p className="text-lg font-semibold tabular-nums">{rupees(a.median)}</p>
                    <p className="text-sm text-muted tabular-nums">
                      {a.rank === 1
                        ? "Cheapest"
                        : a.vs_cheapest_pct !== null
                          ? `${signedPct(a.vs_cheapest_pct)} vs cheapest`
                          : null}
                    </p>
                  </>
                ) : (
                  <NotEnoughData n={a.n} />
                )}
              </div>
            </div>
          </Row>
        ))}
      </RowList>
      <SourceNote>
        Fares from Feb–Mar 2022. Some of these airlines have since merged or stopped flying: see
        &ldquo;How we know&rdquo; below.
      </SourceNote>
    </Section>
  );
}
