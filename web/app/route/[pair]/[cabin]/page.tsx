import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { RouteNotCovered } from "@/components/RouteNotCovered";
import { AirlineRows } from "@/components/route/AirlineRows";
import { AnswerCard } from "@/components/route/AnswerCard";
import { BookingCurve } from "@/components/route/BookingCurve";
import { CurveTable } from "@/components/route/CurveTable";
import { FactorRows } from "@/components/route/FactorRows";
import { HowWeKnow } from "@/components/route/HowWeKnow";
import { ShareButton } from "@/components/route/ShareButton";
import { PageBand, Section, SourceNote } from "@/components/ui";
import { toCurveData } from "@/lib/advice";
import { findRouteClass, loadRouteFile, loadRoutes, type RouteEntry } from "@/lib/data";
import { aboutRupees, cabinLabel, date, dayRange, pct, routeHref } from "@/lib/format";
import type { CabinClass, RouteClass } from "@/lib/schema";

/**
 * Route advice (SPEC 11, screen 2) at /route/DEL-BOM/economy/.
 *
 * Every route x class in routes.json is prerendered at build time (static
 * export), so the advice arrives as finished HTML: no data fetch, no spinner.
 * Any other URL is a 404, which shows the friendly "not covered" page.
 */
export const dynamicParams = false;

export async function generateStaticParams() {
  const { routes } = await loadRoutes();
  return routes.flatMap((r) =>
    r.classes.map((c) => ({ pair: `${r.from}-${r.to}`, cabin: c.cabin_class })),
  );
}

type Props = PageProps<"/route/[pair]/[cabin]">;

async function resolve(params: Props["params"]) {
  const { pair, cabin } = await params;
  const [from = "", to = ""] = pair.split("-");
  return findRouteClass(from, to, cabin);
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const found = await resolve(params);
  if (!found) return { title: "Route not covered" };
  const { route, cls } = found;
  const title = `${route.from_city} to ${route.to_city}, ${cabinLabel(cls.cabin_class).toLowerCase()}`;
  const description = shareText(route, cls);
  return { title, description, openGraph: { title, description } };
}

/** One sentence used for the meta description and the share sheet. */
function shareText(route: RouteEntry, cls: RouteClass): string {
  const where = `${route.from_city} to ${route.to_city} (${cls.cabin_class})`;
  if (!cls.available) return `${where}: not covered. ${cls.reason}`;
  const w = dayRange(cls.best_window.from_day, cls.best_window.to_day);
  return cls.savings_rupees > 0
    ? `${where}: book ${w} ahead to save about ${aboutRupees(cls.savings_rupees)} (${pct(cls.savings_pct)}) vs the last 3 days.`
    : `${where}: booking early did not save money in our data.`;
}

export default async function RoutePage({ params }: Props) {
  const found = await resolve(params);
  if (!found) notFound();
  const { route, cls } = found;
  const { cities } = await loadRoutes();

  const band = (
    <PageBand>
      <Link
        href="/"
        className="-ml-1 inline-flex min-h-11 items-center gap-1 rounded-sm px-1 text-sm text-white/85 hover:text-white"
      >
        <span aria-hidden="true">‹</span> Change route
      </Link>
      <div className="flex items-start justify-between gap-3">
        <h1 className="text-2xl leading-tight font-bold">
          {route.from_city} <span aria-hidden="true">→</span>
          <span className="sr-only">to</span> {route.to_city}
        </h1>
        <ShareButton
          title={`${route.from_city} to ${route.to_city} · When2Fly`}
          text={shareText(route, cls)}
        />
      </div>
      <ClassSwitch route={route} current={cls.cabin_class} />
    </PageBand>
  );

  if (!cls.available) {
    const other = route.classes.find((c) => c.cabin_class !== cls.cabin_class && c.available);
    return (
      <>
        {band}
        <main className="mx-auto w-full max-w-120 px-4">
          <RouteNotCovered
            heading={`${cabinLabel(cls.cabin_class)} class isn't covered on this route`}
            reason={cls.reason}
            cityNames={cities.map((c) => c.name)}
            alternative={
              other
                ? { href: routeHref(route.from, route.to, other.cabin_class), label: `See ${other.cabin_class} instead` }
                : undefined
            }
          />
        </main>
      </>
    );
  }

  const data = await loadRouteFile(cls.file);
  const { summary } = data;
  const saves = summary.savings_rupees > 0;
  const w = summary.best_window;
  // Only the fields the interactive chart needs are sent to the browser.
  const curve = toCurveData(data.curve);

  return (
    <>
      {band}
      <main className="mx-auto w-full max-w-120 px-4">
        <AnswerCard summary={summary} />

        <Section
          id="curve-title"
          title={
            saves
              ? `Fares are lowest ${dayRange(w.from_day, w.to_day)} before departure`
              : "Booking early didn't lower fares on this route"
          }
          subtitle={
            saves
              ? `Typical one-way ${cls.cabin_class} fare by days before departure. The green band is the best window.`
              : `Typical one-way ${cls.cabin_class} fare by days before departure. On this route the last 3 days were not dearer.`
          }
        >
          <BookingCurve
            curve={curve}
            bestWindow={w}
            lastMinute={summary.median_fare_last_minute}
            saves={saves}
          />
          <SourceNote>
            Line: 7-day average of the daily median fare; gaps are days with fewer than 30 fares.
            Source: EaseMyTrip fares seen on {date(data.meta.scraped_on)}.
          </SourceNote>
          <CurveTable curve={data.curve} saves={saves} />
        </Section>

        <AirlineRows airlines={data.airlines} cabin={cls.cabin_class} />
        <FactorRows departures={data.departure_times} stops={data.stops} days={data.days_of_week} />
        <HowWeKnow data={data} />
      </main>
    </>
  );
}

/** Economy | Business as links: each class is its own shareable page. */
function ClassSwitch({ route, current }: { route: RouteEntry; current: CabinClass }) {
  return (
    <nav aria-label="Cabin class" className="mt-3 grid w-full max-w-64 grid-cols-2 gap-1 rounded-lg bg-brand-pressed p-1">
      {route.classes.map((c) => {
        const active = c.cabin_class === current;
        return (
          <Link
            key={c.cabin_class}
            href={routeHref(route.from, route.to, c.cabin_class)}
            aria-current={active ? "page" : undefined}
            className={
              active
                ? "flex h-10 items-center justify-center rounded-md bg-white text-sm font-semibold text-brand"
                : "flex h-10 items-center justify-center rounded-md text-sm text-white hover:bg-brand"
            }
          >
            {cabinLabel(c.cabin_class)}
          </Link>
        );
      })}
    </nav>
  );
}
