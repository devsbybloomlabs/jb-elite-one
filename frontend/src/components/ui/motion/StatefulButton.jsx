/**
 * Stateful Button (after Aceternity's): idle, then a spinner while the work runs, then a tick, then idle again.
 * The look lives in the shared Button (`state` prop, components/ui/index.jsx); this file adds the timing.
 *
 *   <StatefulButton onClick={async () => { ...; return false to stop without a tick }} onSuccess={() => nav(...)}>
 *     Submit
 *   </StatefulButton>
 *
 * `onSuccess` runs once the tick has shown (TICK_MS), so a page that moves on afterwards still shows it.
 * Pages that already track busy with useAction use `useTick()` instead and pass `state` to Button themselves.
 * Reduced motion: the tick appears without drawing in, and the hold is shorter.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui";
import { prefersReducedMotion } from "@/lib/motion";

export const TICK_MS = 520;
const holdMs = () => (prefersReducedMotion() ? 260 : TICK_MS);

/** [doneKey, flash(key)]: flash shows the tick for `key` and resolves when it has been seen; it clears itself. */
export function useTick() {
  const [done, setDone] = useState(null);
  const alive = useRef(true);
  const timer = useRef(0);
  useEffect(() => () => { alive.current = false; clearTimeout(timer.current); }, []);
  const flash = useCallback((key = true) => new Promise((resolve) => {
    if (!alive.current) { resolve(); return; }
    setDone(key);
    clearTimeout(timer.current);
    const ms = holdMs();
    timer.current = setTimeout(() => { resolve(); setTimeout(() => { if (alive.current) setDone((d) => (d === key ? null : d)); }, 400); }, ms);
  }), []);
  return [done, flash];
}

export default function StatefulButton({ onClick, onSuccess, state: forced, children, ...props }) {
  const [busy, setBusy] = useState(false);
  const [done, flash] = useTick();
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);
  const click = async (e) => {
    if (busy || done) return;
    let r;
    setBusy(true);
    try { r = await onClick?.(e); } catch { r = false; } finally { if (alive.current) setBusy(false); }
    if (r === false || r === null) return;
    await flash(true);
    onSuccess?.(r);
  };
  const state = forced || (busy ? "busy" : done ? "done" : undefined);
  return <Button {...props} state={state} onClick={click}>{children}</Button>;
}
