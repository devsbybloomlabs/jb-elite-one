/**
 * Branched Menu (after React Bits' BranchedMenu), the sidebar in Compact mode (components/layout/BranchedNav.jsx).
 * Sections form a trunk; opening one sprouts its items as branches, and a line in JB blue draws to the open page. Only
 * one section is open at a time.
 *
 *   <BranchedMenu label="Modules" open={key} onOpenChange={setKey} activeKey="sales"
 *     sections={[{ label: "Sales", key: "sales", icon: TrendingUp, items: [{ label: "Deal Room", key: "sales", href: "/sales" }] }]}
 *     renderLink={({ item, className, children }) => <Link to={item.href} className={className}>{children}</Link>} />
 *
 * Keyboard: Up and Down move between the visible rows, Right opens a section (or steps into it), Left closes it (or
 * steps back to its head), Enter and Space open or follow. Section heads are buttons with `aria-expanded`; items are
 * whatever `renderLink` returns (links keep their text, href and test ids). React Bits' hugeicons are lucide's.
 * Light and Off: no grow and no line draw.
 */
import { useRef } from "react";
import { ChevronRight } from "lucide-react";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const defaultLink = ({ item, className, children, rowProps, active }) => (
  <a href={item.href} className={className} aria-current={active ? "page" : undefined} {...rowProps}>{children}</a>
);

export default function BranchedMenu({ sections = [], open, onOpenChange, activeKey, renderLink = defaultLink, label = "Menu", className, children }) {
  const { reduced } = useEffects();
  const nav = useRef(null);

  const rows = () => [...(nav.current?.querySelectorAll("[data-branch-row]") || [])];  // closed sections render no rows
  const onKey = (e) => {
    const list = rows();
    const at = list.indexOf(document.activeElement);
    if (at < 0) return;
    const el = list[at];
    const head = el.dataset.branchRow === "head";
    const key = el.closest("[data-branch]")?.dataset.branch;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      list[(at + (e.key === "ArrowDown" ? 1 : -1) + list.length) % list.length]?.focus();
    } else if (e.key === "ArrowRight" && head) {
      e.preventDefault();
      if (open !== key) onOpenChange?.(key);
      else list[at + 1]?.dataset.branchRow === "leaf" && list[at + 1].focus();
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      if (head) { if (open === key) onOpenChange?.(null); }
      else nav.current?.querySelector(`[data-branch="${key}"] [data-branch-row="head"]`)?.focus();
    } else if (e.key === "Home" || e.key === "End") {
      e.preventDefault();
      (e.key === "Home" ? list[0] : list[list.length - 1])?.focus();
    }
  };

  return (
    <nav ref={nav} aria-label={label} onKeyDown={onKey} data-branched-menu="" className={cn("relative flex flex-col gap-0.5", className)}>
      {children}
      {sections.map((s) => {
        const isOpen = open === s.key;
        const hasActive = s.items.some((it) => it.key === activeKey);
        const Icon = s.icon;
        return (
          <div key={s.key} data-branch={s.key} className="relative">
            <button type="button" data-branch-row="head" aria-expanded={isOpen} onClick={() => onOpenChange?.(isOpen ? null : s.key)}
                    className={cn("group flex w-full items-center gap-3 rounded-2xl p-1 pr-3 text-left text-sm font-semibold text-white/85 transition-colors hover:bg-white/[0.03] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb",
                      hasActive && "text-white")}>
              {/* same 40 px tile as the sidebar's other rows (Home Base, Itinerary, Help Desk; Sidebar.jsx Tile) */}
              <span className={cn("relative z-[1] grid h-10 w-10 shrink-0 place-items-center rounded-xl transition-colors",
                hasActive ? "bg-white text-ink-950" : "bg-white/[0.05] text-white/75 group-hover:bg-white/10")}>
                {Icon && <Icon size={18} aria-hidden />}
              </span>
              <span className="min-w-0 flex-1 truncate">{s.label}</span>
              {s.count > 0 && !isOpen && <span aria-hidden className="h-2 w-2 rounded-full bg-jb" />}
              <ChevronRight size={16} aria-hidden className={cn("shrink-0 text-white/35", !reduced && "transition-transform duration-200", isOpen && "rotate-90")} />
            </button>
            {isOpen && (
              <ul className={cn("relative ml-[24px] flex flex-col py-0.5", !reduced && "jb-branch-grow")} data-branch-open="">
                {/* the trunk of the open section */}
                <span aria-hidden className={cn("absolute bottom-3 left-0 top-0 w-px bg-white/[0.12]", !reduced && "jb-branch-trunk")} />
                {s.items.map((it, i) => {
                  const on = it.key === activeKey;
                  return (
                    <li key={it.key} className="relative pl-4">
                      {/* the branch to this item; JB blue (and drawn) for the open page */}
                      <svg aria-hidden className="absolute left-0 top-0 h-full w-4 overflow-visible" preserveAspectRatio="none">
                        <path d="M0.5 0 V 13 Q 0.5 18 6 18 H 14" fill="none" strokeWidth={on ? 1.6 : 1} pathLength="1"
                              className={cn(on ? "stroke-jb" : "stroke-white/[0.14]", !reduced && "jb-branch-line")}
                              style={!reduced ? { animationDelay: `${i * 40}ms` } : undefined} />
                      </svg>
                      {renderLink({
                        item: it,
                        active: on,
                        className: cn("relative flex min-w-0 items-center gap-2 rounded-lg px-2 py-1.5 text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb",
                          on ? "bg-white/[0.07] text-white" : "text-white/60 hover:bg-white/[0.04] hover:text-white"),
                        rowProps: { "data-branch-row": "leaf" },
                        children: it.content ?? it.label,
                      })}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        );
      })}
    </nav>
  );
}
