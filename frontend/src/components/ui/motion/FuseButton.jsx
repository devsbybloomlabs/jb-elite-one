/**
 * Fuse Button (after React Bits' FuseButton), for reversible one-step actions that today show an Undo toast: Approve
 * and Reject, mark a task done, archive a post, send a reminder. Pressing it turns the button into "Undo" while a fuse
 * burns round its edge; when the fuse ends the action is carried out (`onCommit`), and a press on Undo before that
 * cancels it (`onUndo`). Like `lib/undo.js` deferWithUndo, the action also goes out at once if the tab is closed or
 * hidden, so nothing is lost.
 *
 *   <FuseButton label="Approve" doneLabel="Approved" onCommit={() => api.post(...)} onUndo={() => toast("Kept")} />
 *
 * `undoWindow` defaults to 6 s, the deferWithUndo timing the specs already wait out. React Bits' hugeicons are lucide's.
 * Light and Off: no fuse; a plain "Undo" with the seconds left.
 */
import { useEffect, useRef, useState } from "react";
import { Undo2 } from "lucide-react";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

export const FUSE_MS = 6000;

export default function FuseButton({
  label, undoLabel = "Undo", doneLabel, icon, undoWindow = FUSE_MS, onCommit, onUndo, onPress, disabled, className, ...rest
}) {
  const [phase, setPhase] = useState("idle");   // idle | fused | done
  const [left, setLeft] = useState(Math.ceil(undoWindow / 1000));
  const timer = useRef(0);
  const tick = useRef(0);
  const pending = useRef(false);
  const latest = useRef({ onCommit });
  latest.current = { onCommit };
  const { reduced } = useEffects();

  const commit = () => {
    if (!pending.current) return;
    pending.current = false;
    clearTimeout(timer.current); clearInterval(tick.current);
    setPhase("done");
    latest.current.onCommit?.();
  };
  useEffect(() => {
    const flush = () => { if (document.visibilityState === "hidden") commit(); };
    window.addEventListener("pagehide", commit);
    document.addEventListener("visibilitychange", flush);
    return () => { window.removeEventListener("pagehide", commit); document.removeEventListener("visibilitychange", flush); clearTimeout(timer.current); clearInterval(tick.current); };
  }, []);  // eslint-disable-line react-hooks/exhaustive-deps

  const press = () => {
    if (disabled) return;
    if (phase === "fused") {
      pending.current = false;
      clearTimeout(timer.current); clearInterval(tick.current);
      setPhase("idle");
      onUndo?.();
      return;
    }
    if (phase !== "idle") return;
    pending.current = true;
    setPhase("fused");
    setLeft(Math.ceil(undoWindow / 1000));
    onPress?.();
    const start = Date.now();
    tick.current = setInterval(() => setLeft(Math.max(0, Math.ceil((undoWindow - (Date.now() - start)) / 1000))), 250);
    timer.current = setTimeout(commit, undoWindow);
  };

  const fused = phase === "fused";
  return (
    <button type="button" onClick={press} disabled={disabled || phase === "done"} data-phase={phase} {...rest}
            className={cn("relative isolate inline-flex items-center justify-center gap-2 overflow-hidden rounded-full px-4 py-2 text-[14px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb disabled:opacity-60",
              fused ? "bg-white/[0.08] text-white" : "bg-jb text-black", className)}>
      {fused && !reduced && (
        <svg aria-hidden className="pointer-events-none absolute inset-0 h-full w-full" preserveAspectRatio="none">
          {/* full-size rect with a 4px stroke: the outer half is clipped, so 2px shows on the inside of the edge */}
          <rect width="100%" height="100%" rx="20" pathLength="100" fill="none"
                stroke="#1F99DD" strokeWidth="4" className="jb-fuse" style={{ animationDuration: `${undoWindow}ms` }} />
        </svg>
      )}
      {fused ? <Undo2 size={15} aria-hidden /> : icon}
      <span>{fused ? (reduced ? `${undoLabel} (${left})` : undoLabel) : phase === "done" ? doneLabel || label : label}</span>
      <span className="sr-only" aria-live="polite">{fused ? `${doneLabel || label}. ${undoLabel} for ${left} seconds.` : ""}</span>
    </button>
  );
}
