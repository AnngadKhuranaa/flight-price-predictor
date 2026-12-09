"use client";

import Link from "next/link";
import { useState } from "react";

import { Chevron } from "@/components/ui";
import { cabinLabel, listNames, routeHref } from "@/lib/format";
import type { CabinClass } from "@/lib/schema";

export type City = { code: string; name: string };
/** "DEL-BOM" -> per class: null when available, otherwise the reason it is not. */
export type Coverage = Record<string, Partial<Record<CabinClass, string | null>>>;

const CABINS: CabinClass[] = ["economy", "business"];

/** Home screen form: From/To pickers with swap, class toggle, one primary action. */
export function RoutePicker({
  cities,
  coverage,
  defaultFrom,
  defaultTo,
}: {
  cities: City[];
  coverage: Coverage;
  defaultFrom: string;
  defaultTo: string;
}) {
  const [from, setFrom] = useState(defaultFrom);
  const [to, setTo] = useState(defaultTo);
  const [cabin, setCabin] = useState<CabinClass>("economy");

  const name = (code: string) => cities.find((c) => c.code === code)?.name ?? code;
  const classes = coverage[`${from}-${to}`];

  // Friendly message instead of a dead end (SPEC 11: uncovered routes).
  let problem: string | null = null;
  if (from === to) {
    problem = "Pick two different cities.";
  } else if (!classes || !(cabin in classes)) {
    problem = `We don't cover ${name(from)} to ${name(to)}. When2Fly covers flights between ${listNames(cities.map((c) => c.name))}.`;
  } else if (classes[cabin] !== null) {
    problem = `${cabinLabel(cabin)} class on ${name(from)} to ${name(to)} isn't covered: ${classes[cabin]}`;
  }

  return (
    <form
      className="mt-4"
      onSubmit={(e) => e.preventDefault()}
      aria-describedby={problem ? "picker-problem" : undefined}
    >
      <div className="relative">
        <div className="divide-y divide-divider rounded-lg bg-row">
          <CitySelect id="from" label="From" value={from} onChange={setFrom} cities={cities} />
          <CitySelect id="to" label="To" value={to} onChange={setTo} cities={cities} />
        </div>
        {/* Outside the divided list, so it doesn't pick up a divider border. */}
        <button
          type="button"
          onClick={() => {
            setFrom(to);
            setTo(from);
          }}
          aria-label={`Swap cities: fly from ${name(to)} to ${name(from)}`}
          className="absolute top-1/2 right-12 flex size-11 -translate-y-1/2 items-center justify-center rounded-md border border-divider bg-white text-brand hover:bg-row"
        >
          <SwapIcon />
        </button>
      </div>

      <fieldset className="mt-4">
        <legend className="text-sm font-semibold">Class</legend>
        <div className="mt-2 grid grid-cols-2 gap-1 rounded-lg bg-row p-1">
          {CABINS.map((c) => (
            <label
              key={c}
              className="flex h-11 cursor-pointer items-center justify-center rounded-md border border-transparent text-base text-muted has-checked:border-divider has-checked:bg-white has-checked:font-semibold has-checked:text-ink has-focus-visible:outline-2 has-focus-visible:outline-brand"
            >
              <input
                type="radio"
                name="cabin"
                value={c}
                checked={cabin === c}
                onChange={() => setCabin(c)}
                className="sr-only"
              />
              {cabinLabel(c)}
            </label>
          ))}
        </div>
      </fieldset>

      {problem ? (
        <p id="picker-problem" role="status" className="mt-4 rounded-md bg-row px-4 py-3 text-sm">
          {problem}
        </p>
      ) : null}

      {problem ? (
        <button
          type="button"
          disabled
          className="mt-4 h-12 w-full cursor-not-allowed rounded-lg bg-divider text-base font-semibold text-muted"
        >
          Show advice
        </button>
      ) : (
        <Link
          href={routeHref(from, to, cabin)}
          className="mt-4 flex h-12 w-full items-center justify-center rounded-lg bg-brand text-base font-semibold text-white hover:bg-brand-pressed"
        >
          Show advice
        </Link>
      )}
    </form>
  );
}

function CitySelect({
  id,
  label,
  value,
  onChange,
  cities,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (code: string) => void;
  cities: City[];
}) {
  return (
    <div className="relative flex h-16 items-center">
      <label htmlFor={id} className="w-16 shrink-0 pl-4 text-sm text-muted">
        {label}
      </label>
      {/* Native select: accessible, tiny, and the phone's own picker on mobile. */}
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-full min-w-0 flex-1 cursor-pointer appearance-none bg-transparent pr-24 text-lg font-semibold text-ink"
      >
        {cities.map((c) => (
          <option key={c.code} value={c.code}>
            {c.name}
          </option>
        ))}
      </select>
      <Chevron className="pointer-events-none absolute right-4 text-muted" />
    </div>
  );
}

function SwapIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
      <path
        d="M7 3v14M7 3 4 6M7 3l3 3M13 17V3M13 17l-3-3M13 17l3-3"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
