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
  const sheet = useRef(null);
  const drag = useRef(null);
  const [dy, setDy] = useState(0);
  const [dragging, setDragging] = useState(false);

  const down = (e) => {
    drag.current = { y: e.clientY, t: performance.now(), id: e.pointerId };
    e.currentTarget.setPointerCapture?.(e.pointerId);
    setDragging(true);
  };
  const move = (e) => { if (drag.current) setDy(Math.max(0, e.clientY - drag.current.y)); };
  const up = (e) => {
    const d = drag.current;
    if (!d) return;
    drag.current = null;
    setDragging(false);
    const dist = Math.max(0, e.clientY - d.y);
    const speed = dist / Math.max(1, performance.now() - d.t); // px per ms
    if (dist > 110 || (speed > 0.6 && dist > 30)) { setDy(0); onOpenChange(false); } else setDy(0);
  };

  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 bg-black/70 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0"
          style={{ zIndex: z, opacity: dy ? Math.max(0.3, 1 - dy / 500) : undefined }} />
        <DialogPrimitive.Content ref={sheet} data-testid="adaptive-sheet"
          onOpenAutoFocus={(e) => e.preventDefault()}
          style={{ zIndex: z + 1, bottom: kb, transform: dy ? `translateY(${dy}px)` : undefined, transition: dragging ? "none" : "transform 220ms cubic-bezier(.2,.8,.2,1)",
            maxHeight: `calc(100dvh - ${kb}px - env(safe-area-inset-top, 0px) - 12px)` }}
          className={cn("fixed inset-x-0 flex flex-col rounded-t-[28px] bg-ink-800 text-white outline-none data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:slide-out-to-bottom data-[state=open]:slide-in-from-bottom data-[state=open]:duration-300 data-[state=closed]:duration-200 motion-reduce:animate-none", className)}>
          <div onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} style={{ touchAction: "none" }}
            className="shrink-0 cursor-grab select-none px-5 pb-2 pt-2.5 active:cursor-grabbing">
            <span aria-hidden className="mx-auto mb-3 block h-1.5 w-10 rounded-full bg-white/25" />
            <div className="flex items-start gap-3">
              <div className="min-w-0 flex-1">
                <DialogPrimitive.Title className="text-[20px] font-bold leading-tight tracking-tight text-white">{title}</DialogPrimitive.Title>
                {description
                  ? <DialogPrimitive.Description className="mt-1 text-[14px] leading-snug text-white/60">{description}</DialogPrimitive.Description>
                  : <DialogPrimitive.Description className="sr-only">{title}</DialogPrimitive.Description>}
              </div>
              <DialogPrimitive.Close aria-label="Close" onPointerDown={(e) => e.stopPropagation()}
                className="-mr-2 -mt-1 grid h-11 w-11 shrink-0 place-items-center rounded-full text-white/70 active:bg-white/10"><X size={20} /></DialogPrimitive.Close>
            </div>
          </div>
          <div className={cn("min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 pt-2 [&_input]:text-[16px] [&_select]:text-[16px] [&_textarea]:text-[16px]", footer ? "pb-4" : "pb-[calc(1rem+env(safe-area-inset-bottom,0px))]")}>{children}</div>
          {footer && (
            <div className="shrink-0 bg-ink-800 px-5 pb-[calc(0.75rem+env(safe-area-inset-bottom,0px))] pt-3">{footer}</div>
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
      <DialogContent className={cn("max-h-[90vh] overflow-y-auto border-white/10 bg-ink-800 text-white", wide ? "sm:max-w-3xl" : "sm:max-w-lg", className)}>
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
