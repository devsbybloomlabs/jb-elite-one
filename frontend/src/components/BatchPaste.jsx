/** Paste rows from a spreadsheet to create many records at once (P13c, Manager.io batch create). Preview, then create,
 *  with an Undo for 10 minutes. */
import { useState } from "react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { FormDialog, TextArea } from "@/components/biz";

export default function BatchPaste({ entity, label, columns, open, onOpenChange, onDone }) {
  const [text, setText] = useState("");
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const close = () => { setText(""); setPreview(null); onOpenChange(false); };
  const check = async () => {
    setBusy(true);
    try { setPreview((await api.post(`/batch/${entity}`, { text, dry_run: true })).data); } catch (e) { toast.error(errorText(e)); } finally { setBusy(false); }
  };
  const create = async () => {
    setBusy(true);
    try {
      const r = (await api.post(`/batch/${entity}`, { text, dry_run: false })).data;
      toast.success(`${r.created} ${label} created`, { duration: 10000, action: { label: "Undo", onClick: async () => {
        try { const u = (await api.post(`/batch/${r.batch_id}/undo`)).data; toast.success(`Removed ${u.removed}`); onDone?.(); } catch (e) { toast.error(errorText(e)); }
      } } });
      close();
      onDone?.();
    } catch (e) { toast.error(errorText(e)); } finally { setBusy(false); }
  };
  return (
    <FormDialog open={open} onOpenChange={(o) => (o ? onOpenChange(true) : close())} title={`Paste ${label} from a spreadsheet`} wide busy={busy}
      submitLabel={preview ? `Create ${preview.valid}` : "Check rows"} submitDisabled={preview ? !preview.valid : !text.trim()}
      onSubmit={preview ? create : check}
      description={`Copy rows from Excel or Google Sheets with a header row. Columns: ${columns}.`}>
      <TextArea label="Rows" rows={8} value={text} onChange={(e) => { setText(e.target.value); setPreview(null); }} placeholder={columns.replace(/, /g, "\t")} />
      {preview && (
        <div className="max-h-56 overflow-auto rounded-xl bg-inset p-3 text-[13px]" role="region" aria-label="Preview">
          <p className="mb-2 font-semibold text-white">{preview.valid} ready to create{preview.invalid ? `, ${preview.invalid} with problems` : ""}</p>
          <ul className="grid gap-1">
            {preview.preview.map((p) => (
              <li key={p.row} className={p.ok ? "text-white/80" : "text-amber-300"}>Row {p.row}: {p.name || "(no name)"}{p.error ? ` - ${p.error}` : ""}</li>
            ))}
          </ul>
        </div>
      )}
    </FormDialog>
  );
}
