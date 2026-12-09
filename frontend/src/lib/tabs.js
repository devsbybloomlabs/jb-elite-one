import { cn } from "@/lib/utils";

/** The one tab pill. Every tab row in the app (section tabs, admin, finance, radix Tabs, in-page switches) uses it, so
 *  height, padding, radius, weight and the active tint match everywhere. Tabs never carry an info tip: those belong on
 *  the page title. */
export const TAB_BASE = "hit-44 inline-flex h-9 shrink-0 select-none items-center justify-center whitespace-nowrap rounded-xl px-3.5 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb";
// jb-tab-on marks the open tab for the sliding pill (components/ui/motion/TabRow.jsx)
export const TAB_ON = "jb-tab-on bg-jb/15 text-jb-soft";
export const TAB_OFF = "text-white/55 hover:bg-white/5 hover:text-white";
export const tabClass = (active, extra) => cn(TAB_BASE, active ? TAB_ON : TAB_OFF, extra);

/** The scrolling row the pills sit in. Use it through <TabRow> (components/ui/motion/TabRow.jsx), which adds the sliding
 *  pill and fades whichever edge still has tabs past it (data-fade, CSS in index.css), so a cut-off row shows it scrolls.
 *  py-1 (offset by -mt-1) leaves room inside the scrolling row for each pill's 44 px touch area (hit-44). */
export const TAB_ROW = "-mx-1 -mt-1 mb-5 flex gap-1 overflow-x-auto px-1 py-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden";
