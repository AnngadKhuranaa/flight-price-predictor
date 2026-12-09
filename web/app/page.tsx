import { RoutePicker, type Coverage } from "@/components/home/RoutePicker";
import { PageBand, Row, RowList, Section } from "@/components/ui";
import { loadInsights, loadRoutes } from "@/lib/data";
import { count, rupees } from "@/lib/format";
import type { Insight } from "@/lib/schema";

/** Home (SPEC 11, screen 1): the question, the route form, 3 national findings. */
export default async function Home() {
  const [{ cities, routes }, { insights }] = await Promise.all([loadRoutes(), loadInsights()]);

  // Only what the form needs goes to the browser: which classes exist per route.
  const coverage: Coverage = {};
  for (const r of routes) {
    coverage[`${r.from}-${r.to}`] = Object.fromEntries(
      r.classes.map((c) => [c.cabin_class, c.available ? null : c.reason]),
    );
  }
  const totalFares = routes.flatMap((r) => r.classes).reduce((sum, c) => sum + c.sample_size, 0);

  const has = (code: string) => cities.some((c) => c.code === code);
  const defaultFrom = has("DEL") ? "DEL" : cities[0].code;
  const defaultTo = has("BOM") ? "BOM" : cities.find((c) => c.code !== defaultFrom)!.code;

  return (
    <>
      <PageBand>
        <h1 className="text-3xl leading-tight font-bold">When should you book?</h1>
        <p className="mt-2 text-base text-white/85">
          Pick a route to see how far ahead to book, which airline is usually cheapest and how
          much you save.
        </p>
      </PageBand>

      <main className="mx-auto w-full max-w-120 px-4">
        <RoutePicker
          cities={cities}
          coverage={coverage}
          defaultFrom={defaultFrom}
          defaultTo={defaultTo}
        />

        <Section
          id="findings"
          title={`What ${count(totalFares)} fares show`}
          subtitle={`Patterns across all ${routes.length} routes between ${cities.length} cities`}
        >
          <RowList>
            {insights.slice(0, 3).map((insight) => (
              <InsightRow key={insight.id} insight={insight} />
            ))}
          </RowList>
        </Section>
      </main>
    </>
  );
}

function InsightRow({ insight }: { insight: Insight }) {
  const { stat } = insight;
  return (
    <Row>
      <p className="leading-snug font-semibold">{insight.headline}</p>
      <p className="mt-1 flex items-baseline gap-2">
        {/* A standalone big number: proportional figures, not tabular. */}
        <span className="text-2xl font-bold">{statValue(stat)}</span>
        <span className="text-sm text-muted">{stat.label}</span>
      </p>
      <p className="mt-1 text-sm leading-relaxed text-muted">{insight.detail}</p>
    </Row>
  );
}

function statValue(stat: Insight["stat"]): string {
  switch (stat.unit) {
    case "%":
      return `${stat.value}%`;
    case "₹":
      return rupees(stat.value);
    case "days":
      return `${stat.value} days`;
    case "routes":
      return `${stat.value} routes`;
  }
}
