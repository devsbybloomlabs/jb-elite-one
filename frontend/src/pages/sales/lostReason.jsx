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
        <div role="radiogroup" aria-label="Reason for loss" className="flex flex-wrap gap-1.5">
          {(data?.items || []).map((r) => (
            <button key={r} type="button" role="radio" aria-checked={reason === r} onClick={() => setReason(r)} data-testid={`loss-${r}`}
                    className={`min-h-11 rounded-full px-3.5 py-1.5 text-[14px] transition active:scale-[0.97] ${reason === r ? "bg-jb text-black" : "bg-white/[0.07] text-white/85 hover:bg-white/[0.12]"}`}>
              {r}
            </button>
          ))}
        </div>
        <input aria-hidden tabIndex={-1} required value={reason} onChange={() => {}} className="pointer-events-none h-0 w-0 opacity-0" />
      </fieldset>
      <Input label={other ? "What happened?" : "Anything to add? (optional)"} required={other} minLength={other ? 3 : undefined} value={note}
             onChange={(e) => setNote(e.target.value)} placeholder="e.g. They went with a lower quote from a local supplier" />
    </div>
  );
}
