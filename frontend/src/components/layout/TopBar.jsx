/**
 * The phone and tablet top bar (P17A): full width and attached to the top edge, not a floating card. It leaves room for
 * the status bar and notch (safe-area inset), sits clear of the page at first and turns into a translucent, blurred bar
 * with a hairline once content scrolls under it. Left to right: a plain menu icon, a search pill that opens Search, the
 * compact clock button and the avatar (a dot when something is unread) that opens the account sheet.
 * Scroll work is one rAF-throttled passive listener that flips a data attribute; it never re-renders.
 */
import { useEffect, useRef } from "react";
import { Menu, Search } from "lucide-react";
import ClockButton from "@/components/attendance/ClockButton";
import { PhoneMeButton } from "@/components/layout/MeSheet";
import { openSearch } from "@/components/layout/CommandPalette";
import GlassSurface from "@/components/ui/glass/GlassSurface";

export default function TopBar({ onMenu }) {
  const bar = useRef(null);
  useEffect(() => {
    let frame = 0;
    let on = false;
    const run = () => {
      frame = 0;
      if (document.body.hasAttribute("data-scroll-locked")) return;   // a modal froze the page: scrollY reads 0, keep the state
      const next = window.scrollY > 4;
      if (next !== on && bar.current) { on = next; bar.current.dataset.scrolled = String(next); }
    };
    const onScroll = () => { if (!frame) frame = requestAnimationFrame(run); };
    run();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => { cancelAnimationFrame(frame); window.removeEventListener("scroll", onScroll); };
  }, []);

  return (
    // P21 H1: a glass bar (refracts at Full on Chromium, frosted elsewhere, solid at Off) that reaches the top edge in the
    // installed app; the hairline still appears once content scrolls under it
    <GlassSurface as="header" bar refract radius={0} ref={bar} data-testid="phone-topbar" data-scrolled="false"
            className="glass-flat sticky top-0 z-30 -mx-4 -mt-4 mb-3 border-b border-transparent pt-[env(safe-area-inset-top)] transition-[border-color] duration-200 data-[scrolled=true]:border-white/[0.08] motion-reduce:transition-none sm:-mx-6 sm:-mt-6 lg:hidden">
      <div className="flex h-14 items-center gap-1.5 px-2 sm:px-4">
        <button data-tour="menu" type="button" aria-label="Open menu" onClick={onMenu}
                className="grid h-11 w-11 shrink-0 place-items-center rounded-xl text-white/80 transition-colors active:bg-white/[0.1]">
          <Menu size={22} strokeWidth={2} />
        </button>
        <button type="button" onClick={() => openSearch()} data-tour="search" data-testid="search-open" aria-label="Search"
                className="flex h-10 min-w-0 flex-1 items-center gap-2.5 rounded-full border border-white/[0.12] px-3.5 text-[15px] text-white/50 transition-[background-color,transform] active:scale-[0.98] active:bg-white/[0.06]">
          <Search size={17} className="shrink-0" aria-hidden />
          <span className="truncate">Search</span>
        </button>
        <span data-tour="clock" className="contents"><ClockButton /></span>
        <PhoneMeButton />
      </div>
    </GlassSurface>
  );
}
