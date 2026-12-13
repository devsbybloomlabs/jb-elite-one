import { Plus } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, FormDialog, useAction } from "@/components/biz";
import { CompanySelect, LEVEL_TONE, todayIso } from "./common";
import { fmtDay } from "../dayText";

const CERT_TONE = { expired: "red", expiring: "amber", valid: "green", no_expiry: "neutral" };

function Matrix({ company, onEdit }) {
  const [skill, setSkill] = useState("");
  const { data, error } = useApi("/hr/skills/matrix", { company_id: company || undefined });
  const find = useApi(skill ? "/hr/skills/matrix" : null, { skill, company_id: company || undefined });
  if (error) return <Alert>{error}</Alert>;
  const skills = data?.skills || [];
  return (
    <>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <Select label="Who can do this? (dispatch lookup)" className="w-full sm:w-72" value={skill} onChange={(e) => setSkill(e.target.value)}
          options={[{ value: "", label: "Choose a skill" }, ...skills]} />
      </div>
      {skill && (
        <ul className="mb-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {(find.data?.items || []).map((p) => (
            <li key={p.employee_id} className="card p-3">
              <p className="font-medium text-white">{p.name} <span className={`ml-1 text-sm ${LEVEL_TONE[p.level]}`}>level {p.level}</span></p>
              <p className="text-xs text-white/50">{p.position} · {p.company_id}</p>
              {p.certifications.length > 0 && <p className="mt-1 text-xs text-emerald-300">{p.certifications.join(", ")}</p>}
            </li>
          ))}
        </ul>
      )}
      <div className="card overflow-x-auto" tabIndex={0} role="region" aria-label="Skills matrix">
        <table className="w-full min-w-[640px] text-sm">
          <thead>
            <tr className="border-b border-white/[0.06] text-xs text-white/60">
              <th className="sticky left-0 bg-ink-800 px-4 py-3 text-left font-semibold">Employee</th>
              {skills.map((s) => <th key={s} className="px-2 py-3 text-center font-semibold">{s}</th>)}
            </tr>
          </thead>
          <tbody>
            {(data?.rows || []).map((r) => (
              <tr key={r.employee_id} className="border-b border-white/[0.04] last:border-0">
                <td className="sticky left-0 whitespace-nowrap bg-ink-800 px-4 py-2"><span className="text-white">{r.name}</span><span className="block text-xs text-white/45">{r.department}</span></td>
                {skills.map((s) => (
                  <td key={s} className="px-2 py-2 text-center">
                    <button type="button" onClick={() => onEdit({ employee_id: r.employee_id, name: r.name, skill: s, level: String(r.levels[s] || 0) })}
                      aria-label={`${r.name} ${s} level ${r.levels[s] || 0}`}
                      className={`h-8 w-8 rounded-lg text-base font-bold tabular-nums hover:bg-white/5 ${LEVEL_TONE[r.levels[s] || 0]}`}>{r.levels[s] || "·"}</button>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-xs text-white/45">Levels: {Object.entries(data?.levels || {}).filter(([k]) => k !== "0").map(([k, v]) => `${k} ${v}`).join(" · ")}</p>
    </>
  );
}

export default function Skills() {
  const { can } = useAuth();
  const [company, setCompany] = useState("");
  const [version, setVersion] = useState(0);
  const certs = useApi("/hr/certifications", { v: version });
  const trainings = useApi("/hr/trainings", { company_id: company || undefined, v: version });
  const emps = useApi("/hr/employees", { company_id: company || undefined });
  const [run, busy] = useAction();
  const [dlg, setDlg] = useState(null);
  const empOpts = (emps.data?.items || []).map((e) => ({ value: e.id, label: e.name }));
  const refresh = () => setVersion((v) => v + 1);
  const save = async () => {
    const calls = {
      skill: () => api.put("/hr/skills", { employee_id: dlg.employee_id, skill: dlg.skill, level: Number(dlg.level) }),
      cert: () => api.post("/hr/certifications", { employee_id: dlg.employee_id, name: dlg.name, issuer: dlg.issuer || null,
        issued_on: dlg.issued_on || null, expires_on: dlg.expires_on || null }),
      training: () => api.post("/hr/trainings", { title: dlg.title, company_id: dlg.company_id, provider: dlg.provider || null,
        date: dlg.date, hours: Number(dlg.hours), skill: dlg.skill || null, skill_level: Number(dlg.skill_level || 2), attendee_ids: dlg.attendee_ids || [] }),
    };
    if (await run("s", calls[dlg.kind], "Saved")) { setDlg(null); refresh(); }
  };
  const complete = async (t, a) => {
    if (await run(t.id + a.id, () => api.post(`/hr/trainings/${t.id}/attendance`, { employee_id: a.id, status: "completed" }), "Marked completed")) refresh();
  };
  const edit = can("hr", "edit");
  return (
    <>
      <PageHeader title="Skills and training" sub="The skills matrix also answers 'who can do this job' for engineer dispatch."
        actions={edit && (
          <>
            <Button variant="ghost" onClick={() => setDlg({ kind: "skill", level: "3" })}>Set a skill</Button>
            <Button variant="ghost" onClick={() => setDlg({ kind: "cert" })}>Add certification</Button>
            <Button onClick={() => setDlg({ kind: "training", company_id: company || "JBE-PH", date: todayIso(), hours: "8", skill_level: "2" })}><Plus size={15} /> Add training</Button>
          </>
        )} />
      <div className="mb-4"><CompanySelect all value={company} onChange={setCompany} /></div>
      <Matrix key={version} company={company} onEdit={(x) => edit && setDlg({ kind: "skill", ...x })} />
      <div className="mt-6 grid gap-5 lg:grid-cols-2 [&>*]:min-w-0">
        <Card title="Certifications">
          {(certs.data?.items || []).length === 0 && <p className="text-sm text-white/50">No certifications.</p>}
          <ul className="space-y-2 text-sm">
            {(certs.data?.items || []).map((c) => (
              <li key={c.id} className="flex flex-wrap items-baseline justify-between gap-2 border-b border-white/[0.04] pb-2 last:border-0">
                <span className="min-w-0"><span className="text-white">{c.name}</span>
                  <span className="block text-xs text-white/50">{c.employee.name}{c.issuer ? ` · ${c.issuer}` : ""}</span></span>
                <span className="inline-flex items-center gap-2 text-xs text-white/70">{c.expires_on || "no expiry"} <Badge tone={CERT_TONE[c.state]}>{c.state.replace("_", " ")}</Badge></span>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Trainings">
          {(trainings.data?.items || []).length === 0 && <p className="text-sm text-white/50">No trainings yet.</p>}
          <ul className="space-y-3">
            {(trainings.data?.items || []).map((t) => (
              <li key={t.id} className="rounded-xl border border-white/[0.06] p-3 text-sm">
                <p className="font-medium text-white">{t.title}</p>
                <p className="text-xs text-white/50">{fmtDay(t.date)} · {t.hours} h · {t.provider || "In-house"}{t.skill ? ` · raises ${t.skill} to ${t.skill_level}` : ""}</p>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {t.attendees.map((a) => (
                    <li key={a.id} className="inline-flex items-center gap-1 rounded-full bg-white/5 px-2 py-1 text-xs">
                      {a.name} <Badge tone={a.status === "completed" ? "green" : "neutral"}>{a.status}</Badge>
                      {edit && a.status === "registered" && <button type="button" className="text-jb-soft hover:underline" disabled={busy === t.id + a.id} onClick={() => complete(t, a)}>complete</button>}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </Card>
      </div>
      {dlg && (
        <FormDialog open onOpenChange={() => setDlg(null)} busy={busy === "s"} onSubmit={save}
          title={{ skill: "Set a skill level", cert: "Add certification", training: "Add training" }[dlg.kind]}>
          {dlg.kind !== "training" && <Select label="Employee" value={dlg.employee_id || ""} onChange={(e) => setDlg({ ...dlg, employee_id: e.target.value })} options={[{ value: "", label: "Choose" }, ...empOpts]} />}
          {dlg.kind === "skill" && (
            <div className="grid gap-3 sm:grid-cols-2">
              <Input label="Skill" required value={dlg.skill || ""} onChange={(e) => setDlg({ ...dlg, skill: e.target.value })} />
              <Select label="Level" value={dlg.level} onChange={(e) => setDlg({ ...dlg, level: e.target.value })}
                options={["0", "1", "2", "3", "4", "5"].map((v) => ({ value: v, label: v === "0" ? "0 (remove)" : v }))} />
            </div>
          )}
          {dlg.kind === "cert" && (
            <div className="grid gap-3 sm:grid-cols-2">
              <Input label="Certification" required value={dlg.name || ""} onChange={(e) => setDlg({ ...dlg, name: e.target.value })} />
              <Input label="Issuer" value={dlg.issuer || ""} onChange={(e) => setDlg({ ...dlg, issuer: e.target.value })} />
              <Input label="Issued on" type="date" value={dlg.issued_on || ""} onChange={(e) => setDlg({ ...dlg, issued_on: e.target.value })} />
              <Input label="Expires on" type="date" value={dlg.expires_on || ""} onChange={(e) => setDlg({ ...dlg, expires_on: e.target.value })} />
            </div>
          )}
          {dlg.kind === "training" && (
            <>
              <Input label="Title" required value={dlg.title || ""} onChange={(e) => setDlg({ ...dlg, title: e.target.value })} />
              <div className="grid gap-3 sm:grid-cols-2">
                <CompanySelect value={dlg.company_id} onChange={(v) => setDlg({ ...dlg, company_id: v })} className="" />
                <Input label="Provider" value={dlg.provider || ""} onChange={(e) => setDlg({ ...dlg, provider: e.target.value })} />
                <Input label="Date" type="date" required value={dlg.date} onChange={(e) => setDlg({ ...dlg, date: e.target.value })} />
                <Input label="Hours" inputMode="decimal" required value={dlg.hours} onChange={(e) => setDlg({ ...dlg, hours: e.target.value })} />
                <Input label="Skill it builds (optional)" value={dlg.skill || ""} onChange={(e) => setDlg({ ...dlg, skill: e.target.value })} />
                <Select label="Level on completion" value={dlg.skill_level} onChange={(e) => setDlg({ ...dlg, skill_level: e.target.value })} options={["1", "2", "3", "4", "5"]} />
              </div>
              <fieldset>
                <legend className="mb-1.5 text-xs font-medium text-white/60">Attendees</legend>
                <div className="grid max-h-40 gap-1 overflow-y-auto rounded-xl border border-white/10 p-2 sm:grid-cols-2">
                  {empOpts.map((o) => (
                    <label key={o.value} className="flex items-center gap-2 text-sm text-white/80">
                      <input type="checkbox" className="accent-jb" checked={(dlg.attendee_ids || []).includes(o.value)}
                        onChange={(e) => setDlg({ ...dlg, attendee_ids: e.target.checked ? [...(dlg.attendee_ids || []), o.value] : (dlg.attendee_ids || []).filter((x) => x !== o.value) })} />
                      {o.label}
                    </label>
                  ))}
                </div>
              </fieldset>
            </>
          )}
        </FormDialog>
      )}
    </>
  );
}
