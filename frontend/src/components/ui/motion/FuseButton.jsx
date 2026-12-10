/**
 * Fuse Button (after React Bits' FuseButton), for reversible one-step actions that used to show an Undo toast: Approve
 * and Reject on the Sign-off Desk and on expense approvals, mark a task done, send a reminder. Pressing it turns the
 * button into "Undo" while a fuse burns round its edge; when the fuse ends the action is carried out (`onCommit`), and
 * a press on Undo before that cancels it (`onUndo`). Like `lib/undo.js` deferWithUndo, the action also goes out at
 * once if the tab is closed or hidden, or if the button leaves the screen (the person moved on), so nothing is lost.
 *
 *   <FuseButton label="Approve" doneLabel="Approved" cue="approve" guard={() => ok} onCommit={() => api.post(...)} />
 *
 * `undoWindow` defaults to 6 s, the deferWithUndo timing the specs already wait out. `guard` returning false stops the
 * press before the fuse lights (a missing reason, say). `cue` plays the haptic and sound cue on the press (the decision
 * is made then); when the fuse ends the label morphs into a check. `tone`: primary | danger | ghost.
 * React Bits' hugeicons are lucide's. Light and Off: no fuse; a plain "Undo" with the seconds left.
 */
import { useEffect, useRef, useState } from "react";
import { Check, Undo2 } from "lucide-react";
import { useEffects } from "@/lib/effects";
import { cue as feel } from "@/lib/haptics";
import { cn } from "@/lib/utils";

export const FUSE_MS = 6000;

const TONE = {
  primary: "bg-jb text-black hover:bg-jb-soft",
  danger: "bg-red-500/15 text-red-300 hover:bg-red-500/25",
  ghost: "bg-white/5 text-white hover:bg-white/10 light:border light:border-[#ced0d4] light:bg-ink-800 light:hover:bg-ink-700",
};
const EDGE = { primary: "#1F99DD", danger: "#f87171", ghost: "#1F99DD" };

export default function FuseButton({
  label, undoLabel = "Undo", doneLabel, icon, undoWindow = FUSE_MS, onCommit, onUndo, onPress, onPhaseChange, guard, cue,
  tone = "primary", disabled, className, ...rest
}) {
  const [phase, setPhaseState] = useState("idle");   // idle | fused | done
  const [left, setLeft] = useState(Math.ceil(undoWindow / 1000));
  const timer = useRef(0);
  const tick = useRef(0);
  const pending = useRef(false);
  const latest = useRef({ onCommit, onPhaseChange });
  latest.current = { onCommit, onPhaseChange };
  const { reduced } = useEffects();
  const setPhase = (p) => { setPhaseState(p); latest.current.onPhaseChange?.(p); };

  const commit = (unmounting) => {
    if (!pending.current) return;
    pending.current = false;
    clearTimeout(timer.current); clearInterval(tick.current);
    if (!unmounting) setPhase("done");
    latest.current.onCommit?.();
  };
  useEffect(() => {
    const leave = () => commit();
    const flush = () => { if (document.visibilityState === "hidden") commit(); };
    window.addEventListener("pagehide", leave);
    document.addEventListener("visibilitychange", flush);
    return () => {
      window.removeEventListener("pagehide", leave); document.removeEventListener("visibilitychange", flush);
      commit(true);  // the person moved on before the fuse ended: the action still goes out, as with the toast
    };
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
    if (guard && guard() === false) return;
    pending.current = true;
    setPhase("fused");
    setLeft(Math.ceil(undoWindow / 1000));
    if (cue) feel(cue);
    onPress?.();
    const start = Date.now();
    tick.current = setInterval(() => setLeft(Math.max(0, Math.ceil((undoWindow - (Date.now() - start)) / 1000))), 250);
    timer.current = setTimeout(() => commit(), undoWindow);
  };

  const fused = phase === "fused";
  const done = phase === "done";
  return (
    <>
    <button type="button" onClick={press} disabled={disabled || done} data-phase={phase} {...rest}
            className={cn("relative isolate inline-flex min-h-[40px] items-center justify-center gap-2 overflow-hidden rounded-xl px-4 py-2 text-[14px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb disabled:opacity-60 active:scale-[0.97] [@media(pointer:coarse)]:min-h-11",
              fused ? "bg-white/[0.08] text-white light:border light:border-[#ced0d4]" : done ? cn(TONE[tone], "disabled:opacity-100") : TONE[tone], className)}>
      {fused && !reduced && (
        <svg aria-hidden className="pointer-events-none absolute inset-0 h-full w-full" preserveAspectRatio="none">
          {/* full-size rect with a 4px stroke: the outer half is clipped, so 2px shows on the inside of the edge */}
          <rect width="100%" height="100%" rx="12" pathLength="100" fill="none"
                stroke={EDGE[tone] || EDGE.primary} strokeWidth="4" className="jb-fuse" style={{ animationDuration: `${undoWindow}ms` }} />
        </svg>
      )}
      {fused ? <Undo2 size={15} aria-hidden /> : done ? <Check size={16} strokeWidth={3} aria-hidden className={cn(!reduced && "jb-fuse-check")} /> : icon}
      {/* the seconds left are seen, not part of the name, so the name stays "Undo" while it counts down */}
      <span>{fused ? <>{undoLabel}{reduced && <span aria-hidden> ({left})</span>}</> : done ? doneLabel || label : label}</span>
    </button>
    {/* outside the button, or it becomes part of the button's name ("Undo Undo for 6 seconds") */}
    <span className="sr-only" aria-live="polite">{fused ? `${undoLabel} for ${Math.ceil(undoWindow / 1000)} seconds.` : ""}</span>
    </>
  );
}
