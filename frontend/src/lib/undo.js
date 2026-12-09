/**
 * Undo for actions the server cannot reverse (an approval fires payments, journals and payroll the moment it is decided).
 * The screen updates at once and a toast offers Undo for a few seconds; only when that time is up is the request sent.
 * Leaving the page does not cancel it: the timer lives here, not in a component, and closing the tab sends it early.
 */
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { cue as feel } from "@/lib/haptics";

const waiting = new Set();

/** deferWithUndo({ message, run, onUndo, onDone, onFail, ms, cue }): `run` sends the request; `onUndo` puts the screen back. */
export function deferWithUndo({ message, run, onUndo, onDone, onFail, ms = 6000, cue }) {
  if (cue) feel(cue);  // P18A: a tick and a soft blip when the decision is made ("approve", "reject")
  let settled = false;
  const entry = { send: null };
  const send = async () => {
    if (settled) return;
    settled = true;
    waiting.delete(entry);
    toast.dismiss(id);
    try { await run(); onDone?.(); } catch (e) { onFail?.(); toast.error(errorText(e)); }
  };
  entry.send = send;
  waiting.add(entry);
  const timer = setTimeout(send, ms);
  const id = toast(message, {
    duration: ms,
    action: { label: "Undo", onClick: () => { if (settled) return; settled = true; clearTimeout(timer); waiting.delete(entry); onUndo?.(); } },
  });
}

if (typeof window !== "undefined") {
  window.addEventListener("pagehide", () => waiting.forEach((e) => e.send()));
}
