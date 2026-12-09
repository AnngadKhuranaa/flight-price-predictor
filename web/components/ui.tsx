/**
 * Design-system primitives (SPEC section 12). Server-safe: no hooks, no
 * browser APIs, so they render to plain HTML with zero client JavaScript.
 */
import type { ReactNode } from "react";

/** The blue band under the header bar: page title area, white text. */
export function PageBand({ children }: { children: ReactNode }) {
  return (
    <div className="on-brand bg-brand text-white">
      <div className="mx-auto w-full max-w-120 px-4 pt-2 pb-6">{children}</div>
    </div>
  );
}

/** A titled block. The title states the finding; the subtitle says what is measured. */
export function Section({
  id,
  title,
  subtitle,
  children,
}: {
  id: string;
  title: ReactNode;
  subtitle?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="mt-8">
      <h2 id={id} className="text-lg leading-snug font-semibold">
        {title}
      </h2>
      {subtitle ? <p className="mt-1 text-sm text-muted">{subtitle}</p> : null}
      <div className="mt-3">{children}</div>
    </section>
  );
}

/** Light-grey rows separated by 1px dividers. */
export function RowList({ children, label }: { children: ReactNode; label?: string }) {
  return (
    <ul aria-label={label} className="divide-y divide-divider overflow-hidden rounded-lg bg-row">
      {children}
    </ul>
  );
}

export function Row({ children }: { children: ReactNode }) {
  return <li className="px-4 py-3">{children}</li>;
}

export type Tone = "good" | "rise" | "bad" | "neutral";

const DOT: Record<Tone, string> = {
  good: "bg-good",
  rise: "bg-rise",
  bad: "bg-bad",
  neutral: "bg-neutral",
};
const TINT: Record<Tone, string> = {
  good: "bg-good/12",
  rise: "bg-rise/14",
  bad: "bg-bad/10",
  neutral: "bg-neutral/10",
};

/**
 * Status tag: colour is never the only signal. The label is dark text
 * (passes AA on any tint); the status colour sits in the dot and the tint.
 */
export function StatusTag({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-sm px-2 py-0.5 text-xs font-semibold whitespace-nowrap text-ink ${TINT[tone]}`}
    >
      <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${DOT[tone]}`} />
      {children}
    </span>
  );
}

/** Shown wherever a cell has fewer than 30 fares (SPEC 7). */
export function NotEnoughData({ n }: { n: number }) {
  return (
    <span className="text-sm text-muted">
      Not enough data <span className="tabular-nums">({n === 1 ? "1 fare" : `${n} fares`})</span>
    </span>
  );
}

/** Placeholder block while content loads. Pulses only if motion is OK. */
export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`rounded-md bg-row motion-safe:animate-pulse ${className}`} />;
}

/** Native <details>: expandable with no JavaScript, keyboard and screen-reader ready. */
export function Disclosure({
  summary,
  children,
  className = "",
}: {
  summary: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <details className={`group ${className}`}>
      <summary className="flex min-h-11 cursor-pointer items-center justify-between gap-2 text-sm font-semibold text-brand select-none">
        <span>{summary}</span>
        <Chevron className="shrink-0 transition-transform group-open:rotate-180" />
      </summary>
      <div className="pb-1">{children}</div>
    </details>
  );
}

export function Chevron({ className = "" }: { className?: string }) {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" className={className}>
      <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** Data source line under a chart or section. */
export function SourceNote({ children }: { children: ReactNode }) {
  return <p className="mt-2 text-xs leading-relaxed text-muted">{children}</p>;
}
