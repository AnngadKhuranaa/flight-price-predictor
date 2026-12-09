import { PageBand, Skeleton } from "@/components/ui";

/**
 * Shown while a route page's prerendered payload loads during client-side
 * navigation (e.g. after "Show advice"). Same shapes and heights as the real
 * page, so nothing jumps when it arrives.
 */
export default function Loading() {
  return (
    <div role="status" aria-label="Loading route advice">
      <PageBand>
        <div className="flex min-h-11 items-center">
          <div className="h-4 w-28 rounded-sm bg-brand-pressed" />
        </div>
        <div className="h-8 w-56 rounded-md bg-brand-pressed" />
        <div className="mt-3 h-12 w-full max-w-64 rounded-lg bg-brand-pressed" />
      </PageBand>
      <div className="mx-auto w-full max-w-120 px-4">
        <div className="relative -mt-3 rounded-lg border border-divider bg-white p-4">
          <Skeleton className="h-4 w-28" />
          <Skeleton className="mt-2 h-9 w-64" />
          <Skeleton className="mt-3 h-6 w-52" />
          <Skeleton className="mt-4 h-16 w-full" />
          <Skeleton className="mt-4 h-10 w-full" />
        </div>
        <Skeleton className="mt-8 h-6 w-3/4" />
        <Skeleton className="mt-3 h-28 w-full rounded-lg" />
        <Skeleton className="mt-4 h-65 w-full" />
        <Skeleton className="mt-8 h-6 w-2/3" />
        <Skeleton className="mt-3 h-48 w-full rounded-lg" />
      </div>
    </div>
  );
}
