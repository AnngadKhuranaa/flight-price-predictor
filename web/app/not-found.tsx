import type { Metadata } from "next";

import { RouteNotCovered } from "@/components/RouteNotCovered";
import { PageBand } from "@/components/ui";
import { loadRoutes } from "@/lib/data";

export const metadata: Metadata = { title: "Not found" };

/**
 * 404 for any unknown URL. The likeliest cause here is a route we don't cover
 * (e.g. /route/DEL-GOI/economy/), so the page answers that directly.
 */
export default async function NotFound() {
  const { cities } = await loadRoutes();
  return (
    <>
      <PageBand>
        <h1 className="text-3xl leading-tight font-bold">We couldn&apos;t find that</h1>
      </PageBand>
      <main className="mx-auto w-full max-w-120 px-4">
        <RouteNotCovered
          heading="That route or page isn't covered"
          cityNames={cities.map((c) => c.name)}
        />
      </main>
    </>
  );
}
