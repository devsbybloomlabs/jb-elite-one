/** The grouped side list of Treasury (P12) and People Hub (P26E): Manager.io's shape in the JB Elite look. Groups of
 * links with optional counts; on a phone it folds into two tab rows (P27, UI3-11): the groups, then the open group's
 * pages, so 19 pages are never one flat row. `top` sits above the list (a business
 * picker). Item: { to, label, end?, key?, also?: [path prefixes that count as current] }. */
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, matchPath, useLocation } from "react-router-dom";
import { cn } from "@/lib/utils";
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";

/** The list sticks 16px under the top of the window once the page has scrolled, but at the top of the page it starts
 * below the top bar, so a fixed max-height pushed its last rows off the bottom. Size it to the room really left. */
function useFitBelow(anchor, gap = 16) {
  const [maxH, setMaxH] = useState(null);
  useEffect(() => {
    let raf = 0;
    const measure = () => {
      raf = 0;
      const top = Math.max(gap, anchor.current?.getBoundingClientRect().top ?? gap);
      setMaxH(Math.max(160, Math.floor(window.innerHeight - top - gap)));
    };
    const queue = () => { if (!raf) raf = requestAnimationFrame(measure); };
    measure();
    window.addEventListener("scroll", queue, { passive: true });
    window.addEventListener("resize", queue);
    return () => { cancelAnimationFrame(raf); window.removeEventListener("scroll", queue); window.removeEventListener("resize", queue); };
  }, [anchor, gap]);
  return maxH;
}

export default function SideList({ label, groups, counts = {}, top }) {
  const rail = useRef(null);
  const maxH = useFitBelow(rail);
  const { pathname } = useLocation();
  const current = (i, isActive) => isActive || !!i.also?.some((p) => pathname.startsWith(p));
  const phoneGroups = groups.filter((g) => g.items.length).map((g) => ({ name: g.group || g.items[0].label, items: g.items }));
  const at = (i) => !!matchPath({ path: i.to, end: !!i.end }, pathname) || !!i.also?.some((p) => pathname.startsWith(p));
  const active = Math.max(0, phoneGroups.findIndex((g) => g.items.some(at)));
  const pages = phoneGroups[active]?.items || [];
  return (
    <>
      <div className="lg:hidden">
        <TabRow aria-label={label} className={cn(pages.length > 1 && "!mb-2")}>
          {phoneGroups.map((g, i) => (
            <Link key={g.name} to={g.items[0].to} aria-current={i === active ? "true" : undefined} className={tabClass(i === active)}>{g.name}</Link>
          ))}
        </TabRow>
        {pages.length > 1 && (
          <TabRow aria-label={`${label} pages`}>
            {pages.map((i) => (
              <NavLink key={i.to} to={i.to} end={i.end} className={({ isActive }) => tabClass(current(i, isActive))}>{i.label}</NavLink>
            ))}
          </TabRow>
        )}
      </div>
      <aside ref={rail} className="hidden lg:block">
        <div style={maxH ? { maxHeight: maxH } : undefined} className="sticky top-4 space-y-5 overflow-y-auto overscroll-auto pb-4 pr-1 [scrollbar-gutter:stable] [scrollbar-width:thin]">
          {top}
          <nav aria-label={`${label} sections`} className="space-y-4">
            {groups.map((g) => (
              <div key={g.group}>
                {g.group && <p className="px-3 pb-1 text-[13px] text-white/40">{g.group}</p>}
                <ul className="space-y-0.5">
                  {g.items.map((i) => {
                    const n = i.key ? counts[i.key]?.count : null;
                    return (
                      <li key={i.to}>
                        <NavLink to={i.to} end={i.end}
                          className={({ isActive }) => cn("flex items-center justify-between gap-3 rounded-xl px-3 py-2 text-[14px] transition",
                            current(i, isActive) ? "bg-white/[0.06] font-semibold text-white" : "text-white/60 hover:bg-white/[0.03] hover:text-white")}>
                          <span className="truncate">{i.label}</span>
                          {n != null && <span aria-hidden className="shrink-0 text-[13px] tabular-nums text-white/40">{Number(n).toLocaleString("en-US")}</span>}
                        </NavLink>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </nav>
        </div>
      </aside>
    </>
  );
}
