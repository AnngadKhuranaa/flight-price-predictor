"use client";

import { useEffect, useRef, useState } from "react";

type State = "idle" | "copied" | "failed";

/**
 * Share this route's advice: the Web Share API on phones (the native share
 * sheet), otherwise copy the link. The result is announced in text.
 */
export function ShareButton({ title, text }: { title: string; text: string }) {
  const [state, setState] = useState<State>("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  async function share() {
    const url = window.location.href;
    if (typeof navigator.share === "function") {
      try {
        await navigator.share({ title, text, url });
        return;
      } catch (err) {
        // The user closed the share sheet: not an error, nothing to do.
        if (err instanceof DOMException && err.name === "AbortError") return;
        // Anything else: fall through to copying the link.
      }
    }
    let next: State;
    try {
      await navigator.clipboard.writeText(url);
      next = "copied";
    } catch {
      next = "failed";
    }
    setState(next);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setState("idle"), 3000);
  }

  return (
    <div className="flex shrink-0 flex-col items-end">
      <button
        type="button"
        onClick={share}
        className="inline-flex h-11 items-center gap-2 rounded-md border border-white/60 px-3 text-sm font-semibold text-white hover:bg-brand-pressed"
      >
        <ShareIcon />
        {state === "copied" ? "Link copied" : "Share"}
      </button>
      <span role="status" className="mt-1 text-xs text-white/85">
        {state === "failed" ? "Couldn't copy. Use the address bar link." : ""}
      </span>
    </div>
  );
}

function ShareIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path
        d="M8 10V2M8 2 5 5M8 2l3 3M3 8v5a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1V8"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
