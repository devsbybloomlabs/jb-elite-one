import { cn } from "@/lib/utils";

/** The one tab pill. Every tab row in the app (section tabs, admin, finance, radix Tabs, in-page switches) uses it, so
 *  height, padding, radius, weight and the active tint match everywhere. Tabs never carry an info tip: those belong on
 *  the page title. */
export const TAB_BASE = "hit-44 inline-flex h-9 shrink-0 select-none items-center justify-center whitespace-nowrap rounded-xl px-3.5 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb";
export const TAB_ON = "bg-jb/15 text-jb-soft";
export const TAB_OFF = "text-white/55 hover:bg-white/5 hover:text-white";
export const tabClass = (active, extra) => cn(TAB_BASE, active ? TAB_ON : TAB_OFF, extra);

/** The scrolling row the pills sit in. */
// the right edge fades out, so a row that runs past the screen shows there is more to swipe to; pr-7 lets the last tab clear the fade;
// py-1 (offset by -mt-1) leaves room inside the scrolling row for each pill's 44 px touch area (hit-44)
export const TAB_ROW = "-mx-1 -mt-1 mb-5 flex gap-1 overflow-x-auto px-1 py-1 pr-7 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden [mask-image:linear-gradient(90deg,#000_calc(100%-28px),transparent)] [-webkit-mask-image:linear-gradient(90deg,#000_calc(100%-28px),transparent)]";
