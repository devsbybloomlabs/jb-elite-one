import { useState } from "react";
import { Download } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import FileDrop from "@/components/ui/motion/FileDrop";
import MultiStepLoader, { useSteps } from "@/components/ui/motion/MultiStepLoader";

const STATUS = { validated: "amber", committed: "green", rolled_back: "neutral" };

/** PLT-10: upload, validate, review the report, then commit. */
export default function Import() {
  const entities = useApi("/import/entities");
  const batches = useApi("/import/batches");
  const [entity, setEntity] = useState("customers");
  const [report, setReport] = useState(null);
  const [mode, setMode] = useState("insert_only");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  const [steps, track] = useSteps();

  const download = async () => {
    const r = await api.get(`/import/${entity}/template`, { responseType: "blob" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(r.data);
    a.download = `jbelite-import-${entity}.xlsx`;
    a.click();
    URL.revokeObjectURL(a.href);
  };
  const upload = async (file) => {
    if (!file) return;
    setBusy(true); setErr(""); setReport(null); setDone("");
    const fd = new FormData();
    fd.append("file", file);
    try { setReport((await track(["Reading the file", "Checking every row", "Matching existing records"], () => api.post(`/import/${entity}/validate`, fd), `Checking ${file.name}`)).data); batches.reload(); }
    catch (e) { setErr(errorText(e)); }
    finally { setBusy(false); }
  };
  const commit = async () => {
    setBusy(true);
    try {
      const r = (await track(["Saving new records", "Updating existing ones", "Writing the import log"], () => api.post(`/import/batches/${report.batch_id}/commit`, { mode }), `Importing ${report.valid} rows`)).data;
      setDone(`Imported: ${r.inserted} new, ${r.updated} updated, ${r.skipped} skipped.`);
      setReport(null); batches.reload();
    } catch (e) { setErr(errorText(e)); } finally { setBusy(false); }
  };
  const rollback = async (id) => {
    try { await api.post(`/import/batches/${id}/rollback`); batches.reload(); } catch (e) { setErr(errorText(e)); }
  };

  return (
    <div className="space-y-4">
      <MultiStepLoader {...steps} />
      <div className="card space-y-4 p-5">
        <div className="flex flex-wrap items-end gap-2">
          <Select className="min-w-[220px]" label="What are you importing?" value={entity}
                  onChange={(e) => { setEntity(e.target.value); setReport(null); }}
                  options={(entities.data?.items || []).map((e) => ({ value: e.name, label: e.label }))} />
          <Button variant="ghost" onClick={download}><Download size={15} /> Template</Button>
          <FileDrop label="Upload .xlsx or .csv" accept=".xlsx,.csv" disabled={busy} busy={busy} busyText="Checking…" file={null}
            onFile={(f) => f && upload(f)} hint="Drop the filled template here, or choose it" className="min-w-[260px] flex-1" inputProps={{ resetAfter: true }} />
        </div>
        <p className="text-xs text-white/40">Nothing is saved until you review the check and press Import. Import customers before contacts and equipment.</p>
        <Alert>{err}</Alert>
        <Alert kind="info">{done}</Alert>
        {report && (
          <div className="space-y-3 border-t border-white/[0.06] pt-4">
            <div className="flex flex-wrap gap-2 text-sm">
              <Badge>{report.total} rows</Badge>
              <Badge tone="green">{report.valid} ready</Badge>
              <Badge tone="red">{report.invalid} with problems</Badge>
              <Badge tone="blue">{report.new} new</Badge>
              <Badge tone="amber">{report.existing} already exist</Badge>
            </div>
            {report.errors.length > 0 && (
              <div className="max-h-60 overflow-auto rounded-xl bg-ink-900 p-3 text-xs">
                {report.errors.map((e, i) => <p key={i}><span className="text-white/50">Row {e.row}</span> · {e.field}: <span className="text-red-300">{e.message}</span></p>)}
              </div>
            )}
            {report.valid > 0 && (
              <div className="flex flex-wrap items-end gap-2">
                <Select label="Existing records" value={mode} onChange={(e) => setMode(e.target.value)}
                        options={[{ value: "insert_only", label: "Skip them" }, { value: "upsert", label: "Update them" }]} />
                <Button busy={busy} onClick={commit}>Import {report.valid} rows</Button>
                {report.invalid > 0 && <span className="pb-2 text-xs text-white/40">Rows with problems are left out.</span>}
              </div>
            )}
          </div>
        )}
      </div>
      <DataTable loading={batches.loading} rows={batches.data?.items} empty="No imports yet."
        columns={[
          { key: "created_at", label: "When", render: (b) => fmtDateTime(b.created_at) },
          { key: "entity", label: "Type" },
          { key: "filename", label: "File" },
          { key: "summary", label: "Rows", render: (b) => `${b.summary.valid}/${b.summary.total} valid` },
          { key: "status", label: "Status", render: (b) => <Badge tone={STATUS[b.status]}>{b.status.replace("_", " ")}</Badge> },
          { key: "result", label: "Result", render: (b) => (b.result ? `${b.result.inserted} new, ${b.result.updated} updated` : "") },
          { key: "act", label: "", render: (b) => b.status === "committed" && <Button variant="ghost" onClick={() => rollback(b.id)}>Undo</Button> },
        ]} />
    </div>
  );
}
