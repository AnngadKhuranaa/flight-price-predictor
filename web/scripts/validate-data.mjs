// Validate every JSON file in public/data against the zod contract (lib/schema.ts).
//
// Runs before `next build` (npm "prebuild") and on its own with
// `npm run validate:data`. It reports every failing file at once, which is
// easier to act on than the first error a page hits during the build.
// The pages themselves parse the same files again when they are prerendered.
//
// Node >= 22.18 runs the imported .ts file directly (type stripping).
import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  insightsFileSchema,
  modelFileSchema,
  routeFileSchema,
  routesFileSchema,
} from "../lib/schema.ts";

const dataDir = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "public", "data");

const readJson = async (rel) => JSON.parse(await readFile(path.join(dataDir, rel), "utf8"));

const failures = [];
let checked = 0;

async function check(rel, schema) {
  checked += 1;
  const result = schema.safeParse(await readJson(rel));
  if (!result.success) {
    const issues = result.error.issues
      .slice(0, 5)
      .map((i) => `    ${i.path.join(".") || "(root)"}: ${i.message}`);
    failures.push(`${rel}\n${issues.join("\n")}`);
  }
  return result.success ? result.data : null;
}

const routes = await check("routes.json", routesFileSchema);
await check("insights.json", insightsFileSchema);
await check("model.json", modelFileSchema);

// Every route file on disk must be valid, and every available class in
// routes.json must point at a file that exists (and vice versa).
const onDisk = (await readdir(path.join(dataDir, "route"))).filter((f) => f.endsWith(".json"));
for (const file of onDisk) await check(`route/${file}`, routeFileSchema);

if (routes) {
  const linked = new Set(
    routes.routes.flatMap((r) => r.classes.filter((c) => c.available).map((c) => c.file)),
  );
  const disk = new Set(onDisk.map((f) => `route/${f}`));
  for (const f of linked) if (!disk.has(f)) failures.push(`${f}: linked from routes.json but missing`);
  for (const f of disk) if (!linked.has(f)) failures.push(`${f}: on disk but not linked from routes.json`);
}

if (failures.length) {
  console.error(`Data contract check FAILED (${failures.length} problem(s)):\n\n${failures.join("\n\n")}`);
  process.exit(1);
}
console.log(`Data contract check passed: ${checked} files match lib/schema.ts.`);
