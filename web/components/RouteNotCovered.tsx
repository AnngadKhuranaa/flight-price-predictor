import Link from "next/link";

import { listNames } from "@/lib/format";

/**
 * Friendly dead-end (SPEC 11): says why, lists the 6 cities we cover, and
 * offers the way back. Used for unavailable classes and unknown URLs.
 */
export function RouteNotCovered({
  heading,
  reason,
  cityNames,
  alternative,
}: {
  heading: string;
  reason?: string;
  cityNames: string[];
  alternative?: { href: string; label: string };
}) {
  return (
    <div className="mt-6 rounded-lg bg-row p-4">
      <h2 className="text-xl leading-snug font-semibold">{heading}</h2>
      {reason ? <p className="mt-2 text-base">{reason}</p> : null}
      <p className="mt-3 text-base">
        When2Fly covers one-way flights between {listNames(cityNames)}, in economy and business
        class.
      </p>
      <div className="mt-4 flex flex-col gap-2">
        {alternative ? (
          <Link
            href={alternative.href}
            className="flex h-12 items-center justify-center rounded-lg bg-brand font-semibold text-white hover:bg-brand-pressed"
          >
            {alternative.label}
          </Link>
        ) : null}
        <Link
          href="/"
          className={
            alternative
              ? "flex h-12 items-center justify-center rounded-lg border border-divider bg-white font-semibold text-brand"
              : "flex h-12 items-center justify-center rounded-lg bg-brand font-semibold text-white hover:bg-brand-pressed"
          }
        >
          Pick a route
        </Link>
      </div>
    </div>
  );
}
