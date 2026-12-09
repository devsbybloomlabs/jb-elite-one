/**
 * The popup shell shared by Search (Cmd+K) and JB AI (Cmd+J): a centred modal on a computer, a full-height sheet on a
 * phone. On a phone it follows the visual viewport, so the input stays visible above the on-screen keyboard instead of
 * sliding under it. Content is the caller's: a big input on top, results or answers below.
 */
import { useEffect } from "react";
import * as Dialog from "@radix-ui/react-dialog";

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
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[60] bg-black/55 data-[state=closed]:animate-out data-[state=open]:animate-in data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=open]:duration-150 sm:bg-black/45" />
        <Dialog.Content data-testid={testid} onOpenAutoFocus={onOpenAutoFocus}
          className={`fixed inset-x-0 top-[var(--vvt,0px)] z-[61] flex h-[var(--vvh,100dvh)] flex-col overflow-hidden bg-ink-800 pt-[env(safe-area-inset-top)] text-white outline-none
            data-[state=closed]:animate-out data-[state=open]:animate-in data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=open]:duration-200 max-sm:data-[state=open]:slide-in-from-bottom-6 max-sm:data-[state=closed]:slide-out-to-bottom-6
            sm:inset-x-auto sm:left-1/2 sm:top-[10vh] sm:h-auto ${tall ? "sm:h-[min(640px,80vh)]" : "sm:max-h-[min(640px,80vh)]"} sm:w-[min(720px,calc(100vw-2rem))] sm:-translate-x-1/2 sm:rounded-[28px] sm:pt-0 sm:shadow-[0_28px_90px_rgba(0,0,0,0.55)] sm:ring-1 sm:ring-white/10 sm:data-[state=open]:zoom-in-95 sm:data-[state=closed]:zoom-out-95`}>
          <Dialog.Title className="sr-only">{title}</Dialog.Title>
          <Dialog.Description className="sr-only">{description}</Dialog.Description>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
