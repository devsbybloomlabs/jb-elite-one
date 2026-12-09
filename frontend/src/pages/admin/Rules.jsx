import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, errorText } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { toast } from "sonner";
import { Alert, Badge, Button, Input, Select } from "@/components/ui";
import { Switch } from "@/components/ui/shadcn/switch";

const DOC_LABEL = {
  expense: "Expenses", purchase: "Purchases", payment: "Payments", discount: "Discounts", journal: "Manual journals",
  cash_advance: "Cash advances", leave: "Leave", overtime: "Overtime", payroll: "Payroll runs", commission: "Commission runs",
  admin_request: "Admin requests", pm_parts_quote: "PM parts quotations", purchase_request: "Purchase requests",
};

function AuthorityEditor({ value, onChange, roles }) {
  const roleOpts = [{ value: "dept_manager", label: "Requester's department head" }, ...roles.map((r) => ({ value: r.id, label: r.name }))];
  const setTier = (doc, i, patch) => onChange({ ...value, [doc]: value[doc].map((t, j) => (j === i ? { ...t, ...patch } : t)) });
  const addTier = (doc) => {
    const tiers = [...value[doc]];
    const key = doc === "discount" ? "up_to_pct" : "up_to";
    const prev = tiers.length > 1 ? tiers[tiers.length - 2][key] || 0 : 0;
    tiers.splice(tiers.length - 1, 0, { [key]: prev ? prev * 2 : 1000, approver_role: "finance_manager" });
    onChange({ ...value, [doc]: tiers });
  };
  const removeTier = (doc, i) => onChange({ ...value, [doc]: value[doc].filter((_, j) => j !== i) });
  const rem = value.reminders || {};
  return (
    <div className="space-y-5">
      {Object.keys(DOC_LABEL).map((doc) => {
        const key = doc === "discount" ? "up_to_pct" : "up_to";
        return (
          <div key={doc}>
            <p className="mb-2 text-sm font-semibold">{DOC_LABEL[doc]}</p>
            <div className="space-y-2">
              {value[doc].map((t, i) => {
                const last = i === value[doc].length - 1;
                return (
                  <div key={i} className="flex flex-wrap items-end gap-2">
                    <span className="w-6 pb-2.5 text-xs text-white/40">{i + 1}.</span>
                    {last ? (
                      <p className="w-44 pb-2.5 text-sm text-white/60">{(value[doc] || []).length > 1 ? "Anything above" : "Every amount"}</p>
                    ) : (
                      <Input className="w-44" type="number" min="0" step="any" label={doc === "discount" ? "Up to %" : "Up to (PHP)"}
                             value={t[key] ?? ""} onChange={(e) => setTier(doc, i, { [key]: e.target.value === "" ? null : Number(e.target.value) })} />
                    )}
                    <Select className="min-w-[220px] flex-1" label={i === 0 ? "Approver" : undefined} aria-label={`${DOC_LABEL[doc]} tier ${i + 1} approver`} options={roleOpts}
                            value={t.approver_role} onChange={(e) => setTier(doc, i, { approver_role: e.target.value })} />
                    {!last && value[doc].length > 1 && <Button variant="ghost" onClick={() => removeTier(doc, i)}>Remove</Button>}
                  </div>
                );
              })}
              <button type="button" className="py-1.5 text-xs font-semibold text-jb-soft hover:text-jb" onClick={() => addTier(doc)}>+ Add tier</button>
            </div>
          </div>
        );
      })}
      <div>
        <p className="mb-2 text-sm font-semibold">Reminders and escalation</p>
        <div className="flex flex-wrap gap-2">
          <Input className="w-40" type="number" min="1" label="Remind after (h)" value={rem.remind_after_hours}
                 onChange={(e) => onChange({ ...value, reminders: { ...rem, remind_after_hours: Number(e.target.value) } })} />
          <Input className="w-40" type="number" min="1" label="Escalate after (h)" value={rem.escalate_after_hours}
                 onChange={(e) => onChange({ ...value, reminders: { ...rem, escalate_after_hours: Number(e.target.value) } })} />
          <Select className="min-w-[200px]" label="Escalate to" options={roles.map((r) => ({ value: r.id, label: r.name }))}
                  value={rem.escalate_to_role} onChange={(e) => onChange({ ...value, reminders: { ...rem, escalate_to_role: e.target.value } })} />
        </div>
      </div>
    </div>
  );
}

function AutomationEditor({ value, onChange, roles }) {
  return (
    <div className="space-y-2">
      {Object.entries(value).map(([k, cfg]) => (
        <div key={k} className="flex flex-wrap items-end gap-2 border-b border-white/[0.04] pb-2">
          <div className="min-w-[200px] flex-1 pb-2">
            <p className="text-sm font-medium">{cfg.label}</p>
            {cfg.locked && <Badge tone="amber">always needs a person</Badge>}
          </div>
          <Select className="w-44" aria-label={`${cfg.label} mode`} disabled={cfg.locked} value={cfg.mode}
                  options={[{ value: "auto", label: "AI acts alone" }, { value: "human_required", label: "Person approves" }]}
                  onChange={(e) => onChange({ ...value, [k]: { ...cfg, mode: e.target.value } })} />
          <Input className="w-28" type="number" min="0.05" max="1" step="0.05" placeholder="default" label="Threshold"
                 value={cfg.threshold ?? ""} disabled={cfg.mode !== "auto"}
                 onChange={(e) => onChange({ ...value, [k]: { ...cfg, threshold: e.target.value === "" ? null : Number(e.target.value) } })} />
          <Select className="w-52" label="Review by" options={roles.map((r) => ({ value: r.id, label: r.name }))} value={cfg.route_to_role}
                  onChange={(e) => onChange({ ...value, [k]: { ...cfg, route_to_role: e.target.value } })} />
        </div>
      ))}
    </div>
  );
}

function FlagsEditor({ value, onChange, modules }) {
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {modules.filter((m) => m.key !== "admin").map((m) => (
        <label key={m.key} className="flex items-center justify-between rounded-xl bg-white/[0.03] px-3 py-2 text-sm">
          {m.label}
          <Switch checked={value[m.key] !== false} onCheckedChange={(v) => onChange({ ...value, [m.key]: v })} aria-label={m.label} />
        </label>
      ))}
    </div>
  );
}

function JsonEditor({ value, onChange, onValid }) {
  const [text, setText] = useState(JSON.stringify(value, null, 2));
  const [bad, setBad] = useState(false);
  return (
    <>
      <textarea rows={14} spellCheck={false} value={text}
                onChange={(e) => { setText(e.target.value); try { onChange(JSON.parse(e.target.value)); setBad(false); onValid?.(true); } catch { setBad(true); onValid?.(false); } }}
                className="w-full rounded-xl border border-white/10 bg-ink-900 p-3 font-mono text-xs text-white outline-none focus:border-jb" />
      {bad && <p role="alert" className="text-xs text-red-300">This is not valid JSON yet, so Save is off. Your last valid version is what would be saved.</p>}
    </>
  );
}

function Editor({ ruleKey, roles, modules, onSaved }) {
  const { data: rule, reload } = useApi(`/admin/rules/${ruleKey}`);
  const [value, setValue] = useState(null);
  const [reason, setReason] = useState("");
  const [msg, setMsg] = useState({});
  const [valid, setValid] = useState(true);
  useEffect(() => { if (rule) { setValue(rule.value); setMsg({}); } }, [rule]);
  if (!rule || value === null) return null;
  const save = async (confirmed) => {
    if (!reason.trim()) return setMsg({ err: "Add a reason for the change. It goes in the audit trail." });
    try {
      await api.put(`/admin/rules/${ruleKey}`, { value, reason: reason.trim(), placeholder: confirmed ? false : undefined });
      setMsg({});
      toast.success(`${rule.label} saved`, { description: "Logged in the audit trail." });
      setReason("");
      reload();
      onSaved();
    } catch (e) { setMsg({ err: errorText(e) }); }
  };
  const E = { authority_matrix: AuthorityEditor, automation_matrix: AutomationEditor, feature_flags: FlagsEditor }[ruleKey];
  return (
    <div className="card space-y-4 p-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">{rule.label}</h2>
        {rule.placeholder && <Badge tone="amber">PLACEHOLDER</Badge>}
        <span className="ml-auto text-xs text-white/40">v{rule.version} · {fmtDateTime(rule.updated_at)}</span>
      </div>
      <p className="text-sm text-white/55">{rule.description}</p>
      {rule.placeholder && <Alert kind="info">These are starting values. Replace them with JB Elite's rulebook, then save as confirmed.</Alert>}
      {E ? <E value={value} onChange={setValue} roles={roles} modules={modules} /> : <JsonEditor value={value} onChange={setValue} onValid={setValid} />}
      <Input label="Reason for change (goes in the audit trail)" value={reason} required aria-required="true"
             hint="Everything you change is logged with this note." onChange={(e) => setReason(e.target.value)} />
      <Alert>{msg.err}</Alert>
      <Alert kind="info">{msg.ok}</Alert>
      <div className="flex flex-wrap gap-2">
        <Button disabled={!valid} onClick={() => save(false)}>Save</Button>
        {rule.placeholder && <Button variant="ghost" disabled={!valid} onClick={() => save(true)}>Save as confirmed</Button>}
      </div>
      {rule.history?.length > 0 && (
        <details className="text-sm text-white/60">
          <summary className="cursor-pointer text-xs font-semibold text-white/50">Previous versions ({rule.history.length})</summary>
          <ul className="mt-2 space-y-1 text-xs">
            {rule.history.map((h) => <li key={h.version}>v{h.version} by {h.updated_by} · replaced {fmtDateTime(h.replaced_at)}</li>)}
          </ul>
        </details>
      )}
    </div>
  );
}

export default function Rules() {
  const { key } = useParams();
  const nav = useNavigate();
  const rules = useApi("/admin/rules");
  const roles = useApi("/admin/roles");
  const meta = useApi("/meta/modules");
  const items = useMemo(() => rules.data?.items || [], [rules.data]);
  useEffect(() => {
    if (!key && items.length) nav(`/admin/rules/${items.find((r) => r.id === "authority_matrix")?.id || items[0].id}`, { replace: true });
  }, [key, items, nav]);
  return (
    <div className="grid gap-4 lg:grid-cols-[240px_1fr]">
      <div className="card h-fit p-2">
        {items.map((r) => (
          <button key={r.id} onClick={() => nav(`/admin/rules/${r.id}`)}
                  className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition ${key === r.id ? "bg-jb/15 text-jb-soft" : "text-white/70 hover:bg-white/5"}`}>
            <span className="flex-1">{r.label}</span>
            {r.placeholder && <span className="h-2 w-2 rounded-full bg-amber-400" title="Placeholder" />}
          </button>
        ))}
        {items.length === 0 && <div className="space-y-2 p-2" aria-busy="true">{[0, 1, 2, 3, 4, 5].map((i) => <div key={i} className="h-8 animate-pulse rounded-lg bg-white/5" />)}</div>}
        {items.length > 0 && <p className="px-3 pb-2 pt-3 text-[11px] text-white/35"><span className="mr-1 inline-block h-2 w-2 rounded-full bg-amber-400" />awaiting JB Elite's rulebook</p>}
      </div>
      {key && roles.data && meta.data && (
        <Editor key={key} ruleKey={key} roles={roles.data.items} modules={meta.data.modules} onSaved={rules.reload} />
      )}
    </div>
  );
}
