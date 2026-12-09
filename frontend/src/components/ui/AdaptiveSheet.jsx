/**
 * One surface for forms and notices (P17B): a centred dialog on desktop and a bottom sheet on the phone. The sheet has a
 * drag handle you can swipe down to close, sits above the keyboard (visualViewport), keeps the action row pinned above
 * the home bar (safe area) and scrolls only its body. Use `footer` for the actions; they stay in view while you type.
 */
import { useEffect, useRef, useState } from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/shadcn/dialog";
import { usePhone } from "@/components/feed/phone";
import { cn } from "@/lib/utils";
import { useSwipeDismiss } from "@/lib/useSwipeDismiss";
import { ScrollLock } from "@/lib/scrollLock";
import useEdgeFade from "@/components/ui/motion/useEdgeFade";

/** Pixels of the layout viewport the on-screen keyboard covers (0 when there is none). */
function useKeyboardInset(active) {
  const [inset, setInset] = useState(0);
  useEffect(() => {
    const vv = window.visualViewport;
    if (!active || !vv) return undefined;
    const on = () => setInset(Math.max(0, Math.round(window.innerHeight - vv.height - vv.offsetTop)));
    on();
    vv.addEventListener("resize", on);
    vv.addEventListener("scroll", on);
    return () => { vv.removeEventListener("resize", on); vv.removeEventListener("scroll", on); setInset(0); };
  }, [active]);
  return inset;
}

function PhoneSheet({ open, onOpenChange, title, description, children, footer, className, z }) {
  const kb = useKeyboardInset(open);
  const fade = useEdgeFade();  // the scroll area fades at the edge that has more under it
  const dirty = useRef(false);
  const [confirm, setConfirm] = useState(false);
  useEffect(() => { if (open) { dirty.current = false; } else setConfirm(false); }, [open]);
  // Anything typed in the sheet asks before a swipe, a tap outside or Esc throws it away.
  const ask = (o) => { if (!o && dirty.current) setConfirm(true); else onOpenChange(o); };
  const swipe = useSwipeDismiss({ side: "bottom", onDismiss: () => onOpenChange(false), shouldDismiss: () => !dirty.current, onBlocked: () => setConfirm(true) });

  return (
    <DialogPrimitive.Root open={open} onOpenChange={ask}>
      <DialogPrimitive.Portal>
        <ScrollLock />
        <DialogPrimitive.Overlay ref={swipe.setOverlay} className="fixed inset-0 bg-black/70 data-[swiped=true]:!animate-none data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0"
          style={{ zIndex: z }} />
        <DialogPrimitive.Content ref={swipe.setNode} data-testid="adaptive-sheet"
          onOpenAutoFocus={(e) => e.preventDefault()}
          onInput={() => { dirty.current = true; }}
          style={{ zIndex: z + 1, bottom: kb, maxHeight: `calc(100dvh - ${kb}px - env(safe-area-inset-top, 0px) - 12px)` }}
          className={cn("sheet-ease fixed inset-x-0 flex flex-col overscroll-contain rounded-t-[28px] glass text-white outline-none data-[swiped=true]:!animate-none data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:slide-out-to-bottom data-[state=open]:slide-in-from-bottom data-[state=open]:[animation-duration:420ms] data-[state=closed]:duration-200 motion-reduce:animate-none", className)}>
          <div {...swipe.handleProps} className="shrink-0 cursor-grab select-none px-5 pb-2 pt-2.5 active:cursor-grabbing">
            <span aria-hidden className="mx-auto mb-3 block h-1.5 w-10 rounded-full bg-white/25" />
            <div className="flex items-start gap-3">
              <div className="min-w-0 flex-1">
                <DialogPrimitive.Title className="text-[20px] font-bold leading-tight tracking-tight text-white">{title}</DialogPrimitive.Title>
                {description
                  ? <DialogPrimitive.Description className="mt-1 text-[14px] leading-snug text-white/60">{description}</DialogPrimitive.Description>
                  : <DialogPrimitive.Description className="sr-only">{title}</DialogPrimitive.Description>}
              </div>
              <DialogPrimitive.Close aria-label="Close"
                className="-mr-2 -mt-1 grid h-11 w-11 shrink-0 place-items-center rounded-full text-white/70 active:bg-white/10"><X size={20} /></DialogPrimitive.Close>
            </div>
          </div>
          <div ref={fade} className={cn("min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 pt-2 [&_input]:text-[16px] [&_select]:text-[16px] [&_textarea]:text-[16px]", footer ? "pb-4" : "pb-[calc(1rem+env(safe-area-inset-bottom,0px))]")}>{children}</div>
          {footer && (
            <div className="shrink-0 bg-[rgb(var(--glass-tint))] px-5 pb-[calc(0.75rem+env(safe-area-inset-bottom,0px))] pt-3">{footer}</div>
          )}
          {confirm && (
            <div role="alertdialog" aria-label="Discard what you typed?" data-testid="discard-confirm"
                 className="absolute inset-x-3 bottom-3 z-10 rounded-3xl bg-ink-700 p-4 shadow-[0_12px_40px_rgba(0,0,0,0.5)] ring-1 ring-white/10 animate-in fade-in-0 slide-in-from-bottom-4 duration-200">
              <p className="text-[15px] font-semibold">Discard what you typed?</p>
              <p className="mt-0.5 text-[13px] text-white/60">Nothing has been saved yet.</p>
              <div className="mt-3 grid grid-cols-2 gap-2">
                <button type="button" onClick={() => setConfirm(false)} className="h-11 rounded-2xl bg-white/[0.08] text-[15px] font-semibold active:scale-[0.97]">Keep editing</button>
                <button type="button" data-testid="discard-confirm-yes" onClick={() => { dirty.current = false; setConfirm(false); onOpenChange(false); }} className="h-11 rounded-2xl bg-red-500/90 text-[15px] font-semibold text-white active:scale-[0.97]">Discard</button>
              </div>
            </div>
          )}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

/** `z`: raise above a full-screen layer (the phone composer is 70); popovers and menus inside stay at 50 so keep 50 for forms. */
export default function AdaptiveSheet({ open, onOpenChange, title, description, children, footer, wide, className, z = 49 }) {
  const phone = usePhone();
  if (phone) return <PhoneSheet open={open} onOpenChange={onOpenChange} title={title} description={description} footer={footer} className={className} z={z}>{children}</PhoneSheet>;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className={cn("glass max-h-[90vh] overflow-y-auto border-white/10 text-white", wide ? "sm:max-w-3xl" : "sm:max-w-lg", className)}>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description ? <DialogDescription className="text-white/50">{description}</DialogDescription> : <DialogDescription className="sr-only">{title}</DialogDescription>}
        </DialogHeader>
        <div className="space-y-4">{children}</div>
        {footer && <div className="flex justify-end gap-2">{footer}</div>}
      </DialogContent>
    </Dialog>
  );
}
