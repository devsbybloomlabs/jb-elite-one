/**
 * The popup shell shared by Search (Cmd+K) and JB AI (Cmd+J): a centred modal on a computer, a partial-height bottom sheet
 * on a phone (same radius, handle and surface as the account sheet, with a strip of the page left at the top).
 *
 * Keyboard (phones): the sheet is sized and placed against the visual viewport, not the layout viewport. --vvh and --vvt
 * follow `visualViewport` (height and offsetTop), so the sheet's bottom edge is always the top of the on-screen keyboard:
 * no gap, nothing behind it. iOS Safari never shrinks the layout viewport for the keyboard (it only pans and shrinks the
 * visual one), and the installed PWA and Android Chrome behave the same by default, so one rule covers all three. The
 * strip at the top shrinks as the visual viewport does (a CSS clamp, no keyboard detection), and top/height ease so it
 * opens and closes smoothly. The page behind is locked while the sheet is open so iOS cannot scroll it when an input
 * gains focus. Content is the caller's: a big input on top, results or answers below.
 *
 * `actions` are small icon buttons at the right of the handle row (JB AI puts "Open full page" and Close there).
 */
import { useEffect, useLayoutEffect } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { mergeRefs, useSwipeDismiss } from "@/lib/useSwipeDismiss";

const isPhone = () => typeof window !== "undefined" && window.matchMedia("(max-width: 639.98px)").matches;

/** Keeps --vvh / --vvt / --kb in step with the part of the screen the keyboard leaves visible, and locks the page behind. */
function useVisualViewport(active) {
  useLayoutEffect(() => {
    const vv = window.visualViewport;
    if (!active || !vv || !isPhone()) return undefined;
    const root = document.documentElement;
    const sync = () => {
      root.style.setProperty("--vvh", `${Math.round(vv.height)}px`);
      root.style.setProperty("--vvt", `${Math.round(vv.offsetTop)}px`);
      // the keyboard is up when the visible part is clearly shorter than the layout viewport; it covers the home indicator
      root.style.setProperty("--kb", window.innerHeight - vv.height > 100 ? "1" : "0");
    };
    sync();
    vv.addEventListener("resize", sync);
    vv.addEventListener("scroll", sync);
    window.addEventListener("orientationchange", sync);
    return () => {
      vv.removeEventListener("resize", sync);
      vv.removeEventListener("scroll", sync);
      window.removeEventListener("orientationchange", sync);
    };
  }, [active]);

  // freeze the page: iOS scrolls the layout viewport to reveal a focused input, which would drag the page (and the sheet)
  useEffect(() => {
    if (!active || !isPhone()) return undefined;
    const { body } = document;
    const y = window.scrollY;
    const prev = { position: body.style.position, top: body.style.top, left: body.style.left, right: body.style.right, width: body.style.width };
    Object.assign(body.style, { position: "fixed", top: `-${y}px`, left: "0", right: "0", width: "100%" });
    return () => {
      Object.assign(body.style, prev);
      window.scrollTo(0, y);
    };
  }, [active]);
}

// the strip of page left above the sheet: 64px with room to spare, easing down to 12px as the keyboard takes the screen
const GAP = "calc(env(safe-area-inset-top,0px) + clamp(12px, calc(var(--vvh,100dvh) - 520px), 64px))";

export default function Spotlight({ open, onOpenChange, title, description, children, testid, tall = false, onOpenAutoFocus, actions }) {
  useVisualViewport(open);
  const phone = isPhone();
  const swipe = useSwipeDismiss({ side: "bottom", enabled: phone, onDismiss: () => onOpenChange(false) });
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay ref={swipe.setOverlay} className="data-[swiped=true]:!animate-none fixed inset-0 z-[60] bg-black/55 data-[state=closed]:animate-out data-[state=open]:animate-in data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=open]:duration-150 sm:bg-black/45" />
        <Dialog.Content ref={mergeRefs(swipe.setNode)} data-testid={testid} onOpenAutoFocus={onOpenAutoFocus}
          style={{ "--sgap": GAP }}
          className={`data-[swiped=true]:!animate-none overscroll-contain fixed inset-x-0 z-[61] flex flex-col overflow-hidden bg-ink-800 text-white outline-none
            max-sm:top-[calc(var(--vvt,0px)+var(--sgap))] max-sm:h-[calc(var(--vvh,100dvh)-var(--sgap))] max-sm:rounded-t-[28px] max-sm:border-t max-sm:border-white/[0.06]
            max-sm:pb-[calc(env(safe-area-inset-bottom,0px)*(1-var(--kb,0)))] max-sm:[transition:top_260ms_cubic-bezier(0.32,0.72,0,1),height_260ms_cubic-bezier(0.32,0.72,0,1)]
            data-[state=closed]:animate-out data-[state=open]:animate-in data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=open]:duration-200 max-sm:data-[state=open]:slide-in-from-bottom-6 max-sm:data-[state=closed]:slide-out-to-bottom-6
            sm:inset-x-auto sm:left-1/2 sm:top-[10vh] sm:h-auto ${tall ? "sm:h-[min(640px,80vh)]" : "sm:max-h-[min(640px,80vh)]"} sm:w-[min(720px,calc(100vw-2rem))] sm:-translate-x-1/2 sm:rounded-[28px] sm:shadow-[0_28px_90px_rgba(0,0,0,0.55)] sm:ring-1 sm:ring-white/10 sm:data-[state=open]:zoom-in-95 sm:data-[state=closed]:zoom-out-95`}>
          <div className={`grid shrink-0 grid-cols-[1fr_auto_1fr] items-center px-2 sm:px-3 ${actions ? "h-9" : "h-7 sm:hidden"}`}>
            <span aria-hidden />
            <div {...swipe.handleProps} aria-hidden className="grid h-9 w-24 cursor-grab touch-none place-items-center sm:hidden"><span className="h-1 w-9 rounded-full bg-white/25" /></div>
            <span className="col-start-3 flex items-center justify-end gap-0.5">{actions}</span>
          </div>
          <Dialog.Title className="sr-only">{title}</Dialog.Title>
          <Dialog.Description className="sr-only">{description}</Dialog.Description>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
