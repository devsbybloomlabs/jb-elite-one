/**
 * The sidebar's Compact menu (P21 H1): the same sections, links, hrefs and test ids as the Normal list, drawn as a
 * BranchedMenu (one section open at a time, a branch line to the open page). Sidebar.jsx swaps it in for the module list
 * when prefs.nav is "compact", on desktop and in the phone drawer.
 */
import { useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import BranchedMenu from "@/components/ui/motion/BranchedMenu";
import { isModuleActive, modulePath } from "@/components/layout/nav";
import { brandName, plainOf } from "@/lib/brand";

export default function BranchedNav({ sections, state, onNavigate }) {
  const { pathname } = useLocation();
  const { lastPaths = {}, badges = {} } = state || {};
  const activeKey = useMemo(
    () => sections.flatMap((s) => s.items).find((m) => isModuleActive(m.key, pathname))?.key,
    [sections, pathname],
  );
  const activeSection = useMemo(() => sections.find((s) => s.items.some((m) => m.key === activeKey))?.key, [sections, activeKey]);
  const [open, setOpen] = useState(activeSection || null);
  // the section holding the current page opens when the page changes
  useEffect(() => { if (activeSection) setOpen(activeSection); }, [activeSection]);

  const menu = useMemo(() => sections.map((s) => ({
    key: s.key,
    label: s.label,
    icon: s.icon,
    count: s.items.reduce((n, m) => n + (badges[m.key] || 0), 0),
    items: s.items.map((m) => ({ key: m.key, label: brandName(m.key, m.label), href: lastPaths[m.key] || modulePath(m.key) })),
  })), [sections, badges, lastPaths]);

  return (
    <BranchedMenu label="Modules" sections={menu} open={open} onOpenChange={setOpen} activeKey={activeKey}
                  className="gap-1" renderLink={({ item, active, className, rowProps, children }) => (
      <Link to={item.href} onClick={onNavigate} aria-current={active ? "page" : undefined} data-tour={`nav-${item.key}`} className={className} {...rowProps}>
        <span data-nav-dot className={`h-1.5 w-1.5 shrink-0 rounded-full ${active ? "bg-jb" : "bg-transparent"}`} />
        <span data-plain={plainOf(item.key) || undefined} title={plainOf(item.key) || undefined} className="min-w-0 flex-1 truncate leading-tight after:block after:truncate after:text-[10px] after:font-normal after:text-white/40 after:content-[attr(data-plain)]">{children}</span>
        {badges[item.key] > 0 && (
          <span aria-hidden className="grid min-w-[18px] place-items-center rounded-full bg-jb px-1.5 text-[10px] font-bold leading-[18px] text-black">
            {badges[item.key] > 99 ? "99+" : badges[item.key]}
          </span>
        )}
      </Link>
    )} />
  );
}
