/**
 * The line a list shows when it was opened from a figure (Command Deck, a first screen): what the list is narrowed to,
 * how many records match, and a way back to the plain list (SVC-02, P21 D). The count is the list's own total, so it
 * can be read against the figure that linked here.
 *
 *   <LinkedFilter parts={["Late", "Created since Dec 1, 2026"]} count={data?.total} noun="order" onClear={clear} />
 */
import { X } from "lucide-react";
import { useCompanies } from "@/lib/companies";

export function useCompanyName() {
  const list = useCompanies();
  return (id) => list.find((c) => c.value === id)?.label || id;
}

export default function LinkedFilter({ parts, count, noun = "record", onClear }) {
  const shown = (parts || []).filter(Boolean);
  if (!shown.length) return null;
  const n = count == null ? null : `${count} ${count === 1 ? noun : `${noun}s`}`;
  return (
    <div role="status" data-testid="linked-filter" data-count={count ?? ""}
         className="mb-3 flex flex-wrap items-center gap-x-2 gap-y-1 rounded-xl bg-jb/10 px-3 py-2 text-[13px] text-white/80">
      <span className="font-semibold text-jb-soft">{n ?? "Filtered"}</span>
      <span className="min-w-0 text-white/65">{shown.join(" · ")}</span>
      {onClear && (
        <button type="button" onClick={onClear} className="hit-44 ml-auto inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[13px] font-semibold text-jb-soft hover:bg-white/5">
          <X size={13} aria-hidden /> Show all
        </button>
      )}
    </div>
  );
}
