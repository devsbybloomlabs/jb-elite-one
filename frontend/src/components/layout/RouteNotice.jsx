/**
 * What a person sees instead of a silent bounce to Home: "You don't have access to X" for a module their role cannot
 * open, and "Page not found" for an address that does not exist. Both keep the URL, so a saved or shared link makes
 * sense, and offer the way out (Home, or the search box).
 */
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { openSearch } from "@/components/layout/CommandPalette";
import { brandName } from "@/lib/brand";

function Notice({ title, children }) {
  return (
    <section aria-labelledby="route-notice" data-testid="route-notice" className="mx-auto mt-10 max-w-md rounded-[20px] bg-ink-800 p-6 text-center sm:mt-16">
      <h1 id="route-notice" className="text-[22px] font-bold leading-tight tracking-tight text-white">{title}</h1>
      <p className="mt-2 text-[15px] leading-snug text-white/65">{children}</p>
      <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
        <Link to="/home" className="inline-flex h-11 items-center rounded-full bg-jb px-5 text-[15px] font-bold text-black transition active:scale-[0.97]">Go to Home</Link>
        <button type="button" onClick={() => openSearch()} className="inline-flex h-11 items-center gap-2 rounded-full bg-white/[0.08] px-5 text-[15px] font-semibold text-white transition active:scale-[0.97]">
          <Search size={16} aria-hidden /> Search
        </button>
      </div>
    </section>
  );
}

export function NoAccess({ module }) {
  const name = brandName(module, "this page");
  return <Notice title={`You don't have access to ${name}`}>Your role cannot open it. If you need it, ask an admin to add it to your role.</Notice>;
}

export function NotFound() {
  return <Notice title="Page not found">This address does not match a page. Check the link, or search for what you need.</Notice>;
}
