/**
 * The popup shell shared by Search (Cmd+K) and JB AI (Cmd+J): a centred modal on a computer, a full-height sheet on a
 * phone. On a phone it follows the visual viewport, so the input stays visible above the on-screen keyboard instead of
 * sliding under it. Content is the caller's: a big input on top, results or answers below.
 */
import { useEffect } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { mergeRefs, useSwipeDismiss } from "@/lib/useSwipeDismiss";

/** Keeps --vvh / --vvt in step with the part of the screen the keyboard leaves visible (phones only). */
function useVisualViewport(active) {
  useEffect(() => {
    const vv = window.visualViewport;
    if (!active || !vv) return undefined;
    const root = document.documentElement;
    const sync = () => {
      root.style.setProperty("--vvh", `${Math.round(vv.height)}px`);
      root.style.setProperty("--vvt", `${Math.round(vv.offsetTop)}px`);
    };
    sync();
    vv.addEventListener("resize", sync);
    vv.addEventListener("scroll", sync);
    return () => {
      vv.removeEventListener("resize", sync);
      vv.removeEventListener("scroll", sync);
      root.style.removeProperty("--vvh");
      root.style.removeProperty("--vvt");
    };
  }, [active]);
}

export default function Spotlight({ open, onOpenChange, title, description, children, testid, tall = false, onOpenAutoFocus }) {
  useVisualViewport(open);
  // On a phone the popup is a full-height sheet: swipe down (from the handle, or from the top of the list) to close.
  const phone = typeof window !== "undefined" && window.matchMedia("(max-width: 639.98px)").matches;
  const swipe = useSwipeDismiss({ side: "bottom", enabled: phone, onDismiss: () => onOpenChange(false) });
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay ref={swipe.setOverlay} className="data-[swiped=true]:!animate-none fixed inset-0 z-[60] bg-black/55 data-[state=closed]:animate-out data-[state=open]:animate-in data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=open]:duration-150 sm:bg-black/45" />
        <Dialog.Content ref={mergeRefs(swipe.setNode)} data-testid={testid} onOpenAutoFocus={onOpenAutoFocus}
          className={`data-[swiped=true]:!animate-none overscroll-contain fixed inset-x-0 top-[var(--vvt,0px)] z-[61] flex h-[var(--vvh,100dvh)] flex-col overflow-hidden bg-ink-800 pt-[env(safe-area-inset-top)] text-white outline-none
            data-[state=closed]:animate-out data-[state=open]:animate-in data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=open]:duration-200 max-sm:data-[state=open]:slide-in-from-bottom-6 max-sm:data-[state=closed]:slide-out-to-bottom-6
            sm:inset-x-auto sm:left-1/2 sm:top-[10vh] sm:h-auto ${tall ? "sm:h-[min(640px,80vh)]" : "sm:max-h-[min(640px,80vh)]"} sm:w-[min(720px,calc(100vw-2rem))] sm:-translate-x-1/2 sm:rounded-[28px] sm:pt-0 sm:shadow-[0_28px_90px_rgba(0,0,0,0.55)] sm:ring-1 sm:ring-white/10 sm:data-[state=open]:zoom-in-95 sm:data-[state=closed]:zoom-out-95`}>
          <div {...swipe.handleProps} aria-hidden className="grid h-5 shrink-0 cursor-grab touch-none place-items-center sm:hidden"><span className="h-1 w-9 rounded-full bg-white/25" /></div>
          <Dialog.Title className="sr-only">{title}</Dialog.Title>
          <Dialog.Description className="sr-only">{description}</Dialog.Description>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
