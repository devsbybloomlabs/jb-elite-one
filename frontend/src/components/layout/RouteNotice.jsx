/**
 * What a person sees instead of a silent bounce to Home (PLAT-6): "You don't have access to X" for a module their role
 * cannot open, and "Page not found" for an address that does not exist (at the top level and inside every module). Both
 * keep the URL, so a saved or shared link makes sense, and offer the way out: back to the person's own first screen
 * (lib/landing.js, so a rep goes back to their day and the CEO to Command Deck) and the search box.
 */
import { Link, Navigate, useLocation } from "react-router-dom";
import { Search } from "lucide-react";
import { openSearch } from "@/components/layout/CommandPalette";
import { brandName } from "@/lib/brand";
import { useAuth } from "@/lib/auth";
import { landingPath } from "@/lib/landing";

// the first screens lib/landing.js sends people to, named the way the sidebar names them
const LANDING_NAME = { "/home": "Home Base", "/today": "your day", "/hr": "People Hub", "/dashboard": "Command Deck" };

function Notice({ title, kind, children }) {
  const { user, can } = useAuth();
  const to = landingPath(user?.role_ids, can, user?.first_view);
  return (
    <section aria-labelledby="route-notice" data-testid="route-notice" data-kind={kind} className="mx-auto mt-10 max-w-md rounded-[20px] bg-ink-800 p-6 text-center sm:mt-16">
      <h1 id="route-notice" className="text-[22px] font-bold leading-tight tracking-tight text-white">{title}</h1>
      <p className="mt-2 text-[15px] leading-snug text-white/65">{children}</p>
      <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
        <Link to={to} data-testid="route-notice-home" className="inline-flex h-11 items-center rounded-full bg-jb px-5 text-[15px] font-bold text-black transition active:scale-[0.97]">
          Go to {LANDING_NAME[to] || "Home Base"}
        </Link>
        <button type="button" onClick={() => openSearch()} className="inline-flex h-11 items-center gap-2 rounded-full bg-white/[0.08] px-5 text-[15px] font-semibold text-white transition active:scale-[0.97]">
          <Search size={16} aria-hidden /> Search
        </button>
      </div>
    </section>
  );
}

export function NoAccess({ module }) {
  const name = brandName(module, "this page");
  return (
    <Notice kind="no-access" title={`You don't have access to ${name}`}>
      Your role cannot open {name}. If you need it for your work, ask an admin to add it to your role.
    </Notice>
  );
}

export function NotFound() {
  return <Notice kind="not-found" title="Page not found">This address does not match a page. Check the link, or search for what you need.</Notice>;
}

/** An old address that still has saved links (notifications, the AI agent, bookmarks): send it on, keeping the query. */
export function Moved({ to }) {
  const { search } = useLocation();
  return <Navigate to={`${to}${search}`} replace />;
}
