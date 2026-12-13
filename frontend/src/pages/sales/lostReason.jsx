/**
 * "Why was it lost?" (P26F, Squadzip's reason for loss): pick one of the company's reasons, add a note if you like. The
 * text sent is "Reason" or "Reason: note", which is what the loss report groups on (`GET /opportunities/loss-report`).
 */
import { useEffect, useState } from "react";
import { useApi } from "@/lib/useApi";
import { Input } from "@/components/ui";

export default function LostReason({ onChange }) {
  const { data } = useApi("/opportunities/loss-reasons");
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const text = reason ? (note.trim() ? `${reason}: ${note.trim()}` : reason) : "";
  useEffect(() => { onChange(text); }, [text]); // eslint-disable-line react-hooks/exhaustive-deps
  const other = reason === "Other";
  return (
    <div className="grid gap-3">
      <fieldset>
        <legend className="mb-1.5 text-[13px] text-white/60">Why was it lost?</legend>
        {/* real radio inputs: one tab stop, arrow keys move the choice, and the browser's own "pick one" bubble shows on submit */}
        <div role="radiogroup" aria-label="Reason for loss" className="flex flex-wrap gap-1.5">
          {(data?.items || []).map((r, i) => (
            <label key={r} className={`relative inline-flex min-h-11 cursor-pointer items-center rounded-full px-3.5 py-1.5 text-[14px] transition focus-within:ring-2 focus-within:ring-jb active:scale-[0.97] ${reason === r ? "bg-jb text-black" : "bg-white/[0.07] text-white/85 hover:bg-white/[0.12]"}`}>
              <input type="radio" name="loss-reason" value={r} required={i === 0} checked={reason === r} onChange={() => setReason(r)} data-testid={`loss-${r}`}
                     className="absolute inset-0 h-full w-full cursor-pointer opacity-0" />
              {r}
            </label>
          ))}
        </div>
        {!reason && <p className="mt-1.5 text-[12px] text-white/55" data-testid="loss-hint">Pick a reason to continue.</p>}
      </fieldset>
      <Input label={other ? "What happened?" : "Anything to add? (optional)"} required={other} minLength={other ? 3 : undefined} value={note}
             onChange={(e) => setNote(e.target.value)} placeholder="e.g. They went with a lower quote from a local supplier" />
    </div>
  );
}
