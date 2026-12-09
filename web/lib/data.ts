/**
 * Typed loaders for the static JSON in public/data (SPEC section 10).
 *
 * They run on the server only: at `next build` every page is prerendered
 * (static export), so each file is read from disk and parsed with zod once,
 * at build time. A file that breaks the contract fails the build instead of
 * reaching a user. The browser receives finished HTML plus the props a page
 * passes down, never zod or the raw files.
 *
 * Importing node:fs here also guarantees this module cannot end up in a
 * client bundle: the build fails if a client component tries.
 */
import { readFile } from "node:fs/promises";
import path from "node:path";
import { cache } from "react";
import type { z } from "zod";

import {
  insightsFileSchema,
  modelFileSchema,
  routeFileSchema,
  routesFileSchema,
  type RouteClass,
  type RoutesFile,
} from "./schema";

const DATA_DIR = path.join(process.cwd(), "public", "data");

async function loadJson<S extends z.ZodType>(relPath: string, schema: S): Promise<z.infer<S>> {
  const raw: unknown = JSON.parse(await readFile(path.join(DATA_DIR, relPath), "utf8"));
  const result = schema.safeParse(raw);
  if (!result.success) {
    throw new Error(
      `public/data/${relPath} does not match the data contract (lib/schema.ts):\n` +
        result.error.issues.map((i) => `  ${i.path.join(".")}: ${i.message}`).join("\n"),
    );
  }
  return result.data;
}

// cache(): several functions of one page render (generateMetadata, the page,
// not-found) ask for the same file; it is read and parsed once per render.
export const loadRoutes = cache(() => loadJson("routes.json", routesFileSchema));
export const loadInsights = cache(() => loadJson("insights.json", insightsFileSchema));
export const loadModel = cache(() => loadJson("model.json", modelFileSchema));

/** Loads a route file by the path routes.json links to (e.g. "route/DEL-BOM-economy.json"). */
export const loadRouteFile = cache((file: string) => loadJson(file, routeFileSchema));

export type RouteEntry = RoutesFile["routes"][number];

/** Finds one route + class in routes.json, or null if the route is not covered. */
export async function findRouteClass(
  from: string,
  to: string,
  cabin: string,
): Promise<{ route: RouteEntry; cls: RouteClass } | null> {
  const { routes } = await loadRoutes();
  const route = routes.find((r) => r.from === from && r.to === to);
  const cls = route?.classes.find((c) => c.cabin_class === cabin);
  return route && cls ? { route, cls } : null;
}
