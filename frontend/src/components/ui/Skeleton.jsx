/**
 * Skeleton (P21 H2): grey placeholders in the shape of what is loading, so a list never shows blank space or a bare
 * "Loading…" line while it fetches. A soft sheen runs across them at Full; Light and Off show them still (the
 * `jb-skeleton` CSS in index.css follows Motion and effects like every other animation).
 *
 *   <Skeleton className="h-4 w-40" />          one bar
 *   <SkeletonRows rows={6} />                  a list: one line of text and a shorter one per row
 *   <SkeletonRows rows={6} columns={5} />      a table: one bar per column
 *   <SkeletonCards count={4} />                a row of figure cards
 *
 * Screen readers hear one "Loading…" (role="status"); the shapes themselves are hidden from them.
 */
import { cn } from "@/lib/utils";

export function Skeleton({ className, style }) {
  return <span aria-hidden="true" style={style} className={cn("jb-skeleton block rounded-md", className)} />;
}

// widths that vary row to row, so the placeholder reads as text rather than a striped block
const W = ["78%", "62%", "70%", "54%", "66%", "74%", "58%"];

export function SkeletonRows({ rows = 5, columns = 0, label = "Loading…", className }) {
  return (
    <div role="status" aria-live="polite" data-testid="skeleton" className={cn("divide-y divide-white/[0.05]", className)}>
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, i) => (
        columns > 1 ? (
          <div key={i} className="flex items-center gap-4 px-4 py-3.5">
            {Array.from({ length: columns }, (__, c) => (
              <Skeleton key={c} className={cn("h-3.5", c === 0 ? "flex-[2]" : "flex-1")} style={{ maxWidth: c === 0 ? W[i % W.length] : undefined }} />
            ))}
          </div>
        ) : (
          <div key={i} className="space-y-2 px-4 py-3.5">
            <Skeleton className="h-3.5" style={{ width: W[i % W.length] }} />
            <Skeleton className="h-3 w-1/3" />
          </div>
        )
      ))}
    </div>
  );
}

export function SkeletonCards({ count = 4, className, cardClassName = "h-24" }) {
  return (
    <div role="status" aria-live="polite" data-testid="skeleton" className={cn("grid grid-cols-2 gap-3 md:grid-cols-4", className)}>
      <span className="sr-only">Loading…</span>
      {Array.from({ length: count }, (_, i) => <Skeleton key={i} className={cn("rounded-2xl", cardClassName)} />)}
    </div>
  );
}

export default Skeleton;
