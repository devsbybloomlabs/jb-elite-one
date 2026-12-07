import { Link, useLocation } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { NAV_SECTIONS, isModuleActive, modulePath } from "@/components/layout/nav";
import { useAuth } from "@/lib/auth";

const SPECIAL = { me: "My HR", help: "Help center", account: "Account and security", notifications: "Notifications", home: "Home", tags: "Ziptag" };
const titleize = (s) => s.replace(/[-_]/g, " ").replace(/^./, (c) => c.toUpperCase());
// A path segment that holds a record id or number (CUS-0001, a uuid) is not worth a crumb.
const isRecordId = (s) => /\d/.test(s);

// Section > module > sub-page, from the URL. Sections come from the same table the sidebar uses.
export default function Breadcrumb() {
  const { pathname } = useLocation();
  const { modules } = useAuth();
  const segs = pathname.split("/").filter(Boolean);
  const crumbs = [];

  const mod = (modules || []).find((m) => isModuleActive(m.key, pathname));
  if (mod) {
    const section = NAV_SECTIONS.find((s) => s.modules.includes(mod.key));
    if (section) crumbs.push({ label: section.label });
    const base = modulePath(mod.key);
    crumbs.push({ label: mod.label, to: base });
    const sub = pathname.slice(base.length).split("/").filter(Boolean)[0];
    if (sub && !isRecordId(sub)) crumbs.push({ label: titleize(sub) });
  } else if (segs[0]) {
    crumbs.push({ label: SPECIAL[segs[0]] || titleize(segs[0]) });
  }
  if (!crumbs.length) return null;

  return (
    <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-1.5 text-sm sm:flex">
      {crumbs.map((c, i) => {
        const last = i === crumbs.length - 1;
        return (
          <span key={`${c.label}-${i}`} className="flex min-w-0 items-center gap-1.5">
            {i > 0 && <ChevronRight size={13} className="shrink-0 text-white/25" />}
            {c.to && !last
              ? <Link to={c.to} className="truncate text-white/50 transition-colors hover:text-white">{c.label}</Link>
              : <span aria-current={last ? "page" : undefined} className={`truncate ${last ? "font-semibold text-white" : "text-white/50"}`}>{c.label}</span>}
          </span>
        );
      })}
    </nav>
  );
}
