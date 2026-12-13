import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, FormDialog, Status, toMinor, useAction } from "@/components/biz";
import { CompanySelect, todayIso } from "./common";
import { fmtDay } from "../dayText";
import { SkeletonRows } from "@/components/ui/Skeleton";

const STAGES = ["applied", "screening", "interview", "offer", "hired", "rejected"];
const NEXT = { applied: "screening", screening: "interview", interview: "offer" };

function Pipeline({ req, onChange, edit }) {
  const { data, error: candErr, reload } = useApi("/hr/candidates", { requisition_id: req.id });
  const [run, busy] = useAction();
  const [dlg, setDlg] = useState(null);
  const refresh = () => { reload(); onChange(); };
  const move = async (c, stage) => { if (await run(c.id, () => api.post(`/hr/candidates/${c.id}/stage`, { stage }), `Moved to ${stage}`)) refresh(); };
  const save = async () => {
    const call = dlg.kind === "add"
      ? () => api.post("/hr/candidates", { requisition_id: req.id, name: dlg.name, email: dlg.email || null, source: dlg.source || null })
      : () => api.post(`/hr/candidates/${dlg.c.id}/hire`, { hire_date: dlg.hire_date, base_minor: toMinor(dlg.base), employment_type: "probationary" });
    if (await run("s", call, dlg.kind === "add" ? "Candidate added" : "Hired: employee record and onboarding checklist created")) { setDlg(null); refresh(); }
  };
  const cands = data?.items || [];
  return (
    <Card title={`${req.position} · ${req.department}`} actions={edit && req.status === "open" && <Button variant="ghost" onClick={() => setDlg({ kind: "add" })}>Add candidate</Button>}>
      <div className="-mt-2 mb-3 flex flex-wrap items-center gap-x-1.5 text-xs text-white/50">{req.number} · {req.company_id} · {req.hired}/{req.headcount} hired <Status value={req.status === "filled" ? "completed" : req.status} />{req.reason ? ` · ${req.reason}` : ""}</div>
      {candErr && <div className="mb-3"><Alert>{candErr}</Alert></div>}
      <div className="grid gap-2 sm:grid-cols-3 xl:grid-cols-6">
        {STAGES.map((s) => (
          <div key={s} className="min-w-0 rounded-xl bg-white/[0.03] p-2">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-white/40">{s} <span className="text-white/60">{cands.filter((c) => c.stage === s).length}</span></p>
            <ul className="space-y-2">
              {cands.filter((c) => c.stage === s).map((c) => (
                <li key={c.id} className="rounded-lg border border-white/[0.06] p-2 text-sm">
                  <p className="truncate text-white">{c.name}</p>
                  {c.source && <p className="truncate text-xs text-white/45">{c.source}</p>}
                  {edit && (
                    <div className="mt-1 flex flex-wrap gap-2 text-xs">
                      {NEXT[s] && <button type="button" className="inline-flex min-h-8 items-center rounded-md px-2 text-jb-soft hover:bg-white/5 max-sm:min-h-11" disabled={busy === c.id} onClick={() => move(c, NEXT[s])}>To {NEXT[s]}</button>}
                      {s === "offer" && <button type="button" className="inline-flex min-h-8 items-center rounded-md px-2 text-jb-soft hover:bg-white/5 max-sm:min-h-11" onClick={() => setDlg({ kind: "hire", c, hire_date: todayIso(), base: "" })}>Hire</button>}
                      {!["hired", "rejected"].includes(s) && <button type="button" className="inline-flex min-h-8 items-center rounded-md px-2 text-red-300 hover:bg-white/5 max-sm:min-h-11" disabled={busy === c.id} onClick={() => move(c, "rejected")}>Reject</button>}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      {dlg && (
        <FormDialog open onOpenChange={() => setDlg(null)} busy={busy === "s"} onSubmit={save}
          title={dlg.kind === "add" ? "Add candidate" : `Hire ${dlg.c.name}`} submitLabel={dlg.kind === "add" ? "Add" : "Hire"}
          description={dlg.kind === "hire" ? "Creates the employee record and the onboarding checklist from the standard template." : undefined}>
          {dlg.kind === "add" ? (
            <div className="grid gap-3 sm:grid-cols-2">
              <Input label="Name" required value={dlg.name || ""} onChange={(e) => setDlg({ ...dlg, name: e.target.value })} />
              <Input label="Email" type="email" value={dlg.email || ""} onChange={(e) => setDlg({ ...dlg, email: e.target.value })} />
              <Input label="Source" value={dlg.source || ""} onChange={(e) => setDlg({ ...dlg, source: e.target.value })} placeholder="Referral, JobStreet..." />
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              <Input label="Start date" type="date" required value={dlg.hire_date} onChange={(e) => setDlg({ ...dlg, hire_date: e.target.value })} />
              <Input label="Monthly base pay" inputMode="decimal" required value={dlg.base} onChange={(e) => setDlg({ ...dlg, base: e.target.value })} />
            </div>
          )}
        </FormDialog>
      )}
    </Card>
  );
}

function Onboarding({ version }) {
  const { can } = useAuth();
  const { data, error: obErr, reload } = useApi("/hr/onboarding", { status: "open", v: version });
  const [run] = useAction();
  const tick = async (o, i) => { if (await run(i.key, () => api.post(`/hr/onboarding/${o.id}/items/${i.key}`, { done: !i.done }))) reload(); };
  const items = data?.items || [];
  return (
    <Card title="Onboarding checklists">
      {obErr && <Alert>{obErr}</Alert>}
      {data && !items.length && <p className="text-sm text-white/50">No open checklists. Hiring a candidate starts one.</p>}
      <div className="grid gap-4 lg:grid-cols-2">
        {items.map((o) => {
          const done = o.items.filter((i) => i.done).length;
          return (
            <div key={o.id} className="rounded-xl border border-white/[0.06] p-3">
              <p className="font-medium text-white">{o.employee.name} <span className="text-xs text-white/50">starts {fmtDay(o.start)}</span></p>
              <p className="mb-2 text-xs text-white/50">{done} of {o.items.length} done</p>
              <ul className="space-y-1.5">
                {o.items.map((i) => (
                  <li key={i.key}>
                    <label className="flex items-start gap-2 text-sm">
                      <input type="checkbox" className="mt-0.5 accent-jb" checked={i.done} disabled={!can("hr", "edit")} onChange={() => tick(o, i)} />
                      <span className={i.done ? "text-white/40 line-through" : "text-white/85"}>{i.task}
                        <span className="block text-xs text-white/40">{(i.owner || "").replace("_", " ")} · due {i.due_on}</span></span>
                    </label>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
    </Card>
  );
}

export default function Recruitment() {
  const { can } = useAuth();
  const [status, setStatus] = useState("open");
  const [version, setVersion] = useState(0);
  const { data, loading, error } = useApi("/hr/requisitions", { status, v: version });
  const [run, busy] = useAction();
  const [f, setF] = useState(null);
  const add = async () => {
    if (await run("r", () => api.post("/hr/requisitions", { ...f, headcount: Number(f.headcount || 1) }), "Requisition opened")) { setF(null); setVersion((v) => v + 1); }
  };
  return (
    <>
      <PageHeader title="Recruitment and onboarding" sub="Requisitions, the candidate pipeline and onboarding checklists for new hires."
        actions={can("hr", "create") && <Button onClick={() => setF({ company_id: "JBE-PH", department: "Service", position: "", headcount: "1" })}>Open requisition</Button>} />
      <div className="mb-4"><Select label="Requisitions" className="w-48" value={status} onChange={(e) => setStatus(e.target.value)}
        options={[{ value: "open", label: "Open" }, { value: "filled", label: "Filled" }, { value: "all", label: "All" }]} /></div>
      <div className="space-y-5">
        {error && <Alert>{error}</Alert>}
        {loading && !data && <SkeletonRows rows={3} label="Loading requisitions" />}
        {(data?.items || []).map((r) => <Pipeline key={r.id + version} req={r} edit={can("hr", "edit")} onChange={() => setVersion((v) => v + 1)} />)}
        {data && !data.items.length && <p className="text-sm text-white/50">No requisitions.</p>}
        <Onboarding version={version} />
      </div>
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title="Open requisition" busy={busy === "r"} onSubmit={add} submitLabel="Open">
          <div className="grid gap-3 sm:grid-cols-2">
            <CompanySelect value={f.company_id} onChange={(v) => setF({ ...f, company_id: v })} className="" />
            <Select label="Department" value={f.department} onChange={(e) => setF({ ...f, department: e.target.value })}
              options={["Sales", "Service", "Purchasing", "Logistics", "Finance", "HR", "Management"]} />
            <Input label="Position" required value={f.position} onChange={(e) => setF({ ...f, position: e.target.value })} />
            <Input label="Headcount" type="number" min="1" value={f.headcount} onChange={(e) => setF({ ...f, headcount: e.target.value })} />
          </div>
          <Input label="Why" value={f.reason || ""} onChange={(e) => setF({ ...f, reason: e.target.value })} />
        </FormDialog>
      )}
    </>
  );
}
