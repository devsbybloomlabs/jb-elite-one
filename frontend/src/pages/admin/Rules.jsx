import { useEffect, useMemo, useState } from "react";
import { ChevronDown } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { api, errorText } from "@/lib/api";
import { fmtDateTime, fmtWhole, roleLabel, withoutFeatureIds } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useMedia } from "@/lib/useMedia";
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
                    ) : t.always ? (
                      <p className="w-44 pb-2.5 text-sm text-white/60">Signs at every amount</p>
                    ) : (
                      doc === "discount" ? (
                        <Input className="w-44" type="number" min="0" step="any" label="Up to %"
                               value={t[key] ?? ""} onChange={(e) => setTier(doc, i, { [key]: e.target.value === "" ? null : Number(e.target.value) })} />
                      ) : (
                        <Input className="w-44" type="text" inputMode="numeric" label="Up to (PHP)"
                               value={t[key] == null ? "" : Number(t[key]).toLocaleString("en-US")}
                               onChange={(e) => { const raw = e.target.value.replace(/,/g, ""); if (raw === "") setTier(doc, i, { [key]: null }); else if (/^\d+$/.test(raw)) setTier(doc, i, { [key]: Number(raw) }); }} />
                      )
                    )}
                    <Select className="min-w-[220px] flex-1" label={i === 0 ? "Approver" : undefined} aria-label={`${DOC_LABEL[doc]} tier ${i + 1} approver`} options={roleOpts}
                            value={t.approver_role} onChange={(e) => setTier(doc, i, { approver_role: e.target.value })} />
                    {!last && doc !== "discount" && (
                      <label className="flex min-h-11 items-center gap-2 pb-1 text-xs text-white/60">
                        <Switch checked={!!t.always} aria-label={`${DOC_LABEL[doc]} tier ${i + 1} signs at every amount`}
                                onCheckedChange={(on) => setTier(doc, i, on ? { always: true, [key]: undefined } : { always: undefined, [key]: 1000 })} />
                        Always
                      </label>
                    )}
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

const SALES_ROLES = ["sales_rep", "sales_manager"];
const toPeso = (minor) => (minor == null ? "" : String(Math.round(minor) / 100));
const toMinor = (peso) => Math.round(Number(String(peso).replace(/,/g, "")) * 100);

/** Sales targets in pesos (PLAT-29). The rule stores whole centavos (`monthly_php_minor`, `by_user`); people type pesos
 * here and see the amount written out, so nobody is 100x off. Values stay placeholders until JB Elite confirms them. */
function SalesTargetsEditor({ value, onChange, onValid }) {
  const users = useApi("/admin/users", { active: true });
  const people = useMemo(() => (users.data?.items || []).filter((u) => u.role_ids?.some((r) => SALES_ROLES.includes(r))), [users.data]);
  const name = (id) => (users.data?.items || []).find((u) => u.id === id)?.name || id;
  const [base, setBase] = useState(toPeso(value.monthly_php_minor));
  const [rows, setRows] = useState(() => Object.entries(value.by_user || {}).map(([id, m]) => ({ id, peso: toPeso(m) })));
  const [pick, setPick] = useState("");
  const push = (b, rs) => {
    const okNum = (x) => x !== "" && Number.isFinite(Number(String(x).replace(/,/g, ""))) && Number(String(x).replace(/,/g, "")) >= 0;
    const good = okNum(b) && rs.every((r) => okNum(r.peso));
    onValid?.(good);
    if (good) onChange({ ...value, monthly_php_minor: toMinor(b), by_user: Object.fromEntries(rs.map((r) => [r.id, toMinor(r.peso)])) });
  };
  const setRow = (i, peso) => { const rs = rows.map((r, j) => (j === i ? { ...r, peso } : r)); setRows(rs); push(base, rs); };
  const drop = (i) => { const rs = rows.filter((_, j) => j !== i); setRows(rs); push(base, rs); };
  const add = () => {
    if (!pick || rows.some((r) => r.id === pick)) return;
    const rs = [...rows, { id: pick, peso: base }];
    setRows(rs); setPick(""); push(base, rs);
  };
  const words = (peso) => (peso !== "" && Number.isFinite(Number(String(peso).replace(/,/g, ""))) ? fmtWhole(toMinor(peso), "PHP") : "");
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <Input className="w-56" type="number" min="0" step="1000" inputMode="decimal" label="Monthly target per rep (PHP)" value={base}
               onChange={(e) => { setBase(e.target.value); push(e.target.value, rows); }} />
        <p className="pb-2.5 text-sm text-white/60">{words(base)} a month for every rep without their own target</p>
      </div>
      <div>
        <p className="mb-2 text-sm font-medium">Different target for named people</p>
        {rows.length === 0 && <p className="text-sm text-white/45">Nobody has their own target yet.</p>}
        <ul className="space-y-2">
          {rows.map((r, i) => (
            <li key={r.id} className="flex flex-wrap items-center gap-3 rounded-xl bg-white/[0.03] px-3 py-2">
              <span className="min-w-[160px] flex-1 text-sm">{name(r.id)}</span>
              <Input className="w-44" type="number" min="0" step="1000" inputMode="decimal" aria-label={`Monthly target for ${name(r.id)} (PHP)`}
                     value={r.peso} onChange={(e) => setRow(i, e.target.value)} />
              <span className="w-36 text-sm text-white/55">{words(r.peso)}</span>
              <Button variant="ghost" onClick={() => drop(i)}>Remove</Button>
            </li>
          ))}
        </ul>
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <Select className="min-w-[240px]" label="Add a person" value={pick} onChange={(e) => setPick(e.target.value)}
                  options={[{ value: "", label: users.data ? "Choose a sales person" : "Loading people..." },
                    ...people.filter((u) => !rows.some((r) => r.id === u.id)).map((u) => ({ value: u.id, label: `${u.name} · ${u.email}` }))]} />
          <Button variant="ghost" disabled={!pick} onClick={add}>Add</Button>
        </div>
      </div>
      <p className="text-xs text-white/45">Amounts are in pesos. They are stored to the centavo, so PHP 2,500,000 is saved exactly as typed.</p>
    </div>
  );
}

function JsonEditor({ value, onChange, onValid }) {
  const [text, setText] = useState(JSON.stringify(value, null, 2));
  const [bad, setBad] = useState(false);
  return (
    <>
      <textarea rows={14} spellCheck={false} value={text} aria-label="Rule value (JSON)"
                onChange={(e) => { setText(e.target.value); try { onChange(JSON.parse(e.target.value)); setBad(false); onValid?.(true); } catch { setBad(true); onValid?.(false); } }}
                className="w-full rounded-xl border border-white/10 bg-ink-900 p-3 font-mono text-xs text-white outline-none focus:border-jb" />
      {bad && <p role="alert" className="text-xs text-red-300">This is not valid JSON yet, so Save is off. Your last valid version is what would be saved.</p>}
    </>
  );
}

/** P28 FLOW4-18: roles the saved matrix or department heads name that nobody active holds, per company. */
function ApproverGaps({ data }) {
  const rows = data?.items || [];
  if (!rows.length) return null;
  const byRole = {};
  rows.forEach((g) => { (byRole[g.role] ||= { where: g.used_for, companies: [] }).companies.push(g.company_id); });
  return (
    <Alert kind="warning">
      <span data-testid="approver-gaps">
        Nobody active holds {Object.entries(byRole).map(([role, g]) => `${roleLabel(role)} (${g.companies.join(", ")})`).join("; ")}.
        {" "}Requests that reach these steps skip them, or wait for the CEO when no step is left. Give the role to someone in People Hub or Control Room > Users, or pick another role here.
      </span>
    </Alert>
  );
}

function Editor({ ruleKey, roles, modules, onSaved }) {
  const { data: rule, reload } = useApi(`/admin/rules/${ruleKey}`);
  const watchesHolders = ruleKey === "authority_matrix" || ruleKey === "department_heads";
  const gaps = useApi(watchesHolders ? "/admin/approval-gaps" : null);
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
      toast.success(`${withoutFeatureIds(rule.label)} saved`, { description: "Logged in the audit trail." });
      setReason("");
      reload();
      gaps.reload?.();
      onSaved();
    } catch (e) { setMsg({ err: errorText(e) }); }
  };
  const E = { authority_matrix: AuthorityEditor, automation_matrix: AutomationEditor, feature_flags: FlagsEditor, sales_targets: SalesTargetsEditor }[ruleKey];
  const label = withoutFeatureIds(rule.label);
  const description = ruleKey === "sales_targets"
    ? "Monthly sales target for each rep, in pesos, with a different target for named people. Field targets, the forecast and commissions measure against it."
    : withoutFeatureIds(rule.description);
  return (
    <div className="card space-y-4 p-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">{label}</h2>
        {rule.placeholder && <Badge tone="amber">PLACEHOLDER</Badge>}
        <span className="ml-auto text-xs text-white/40">v{rule.version} · {fmtDateTime(rule.updated_at)}</span>
      </div>
      <p className="text-sm text-white/55">{description}</p>
      {watchesHolders && <ApproverGaps data={gaps.data} />}
      {rule.placeholder && <Alert kind="info">These are starting values. Replace them with JB Elite's rulebook, then save as confirmed.</Alert>}
      {E ? <E value={value} onChange={setValue} onValid={setValid} roles={roles} modules={modules} /> : <JsonEditor value={value} onChange={setValue} onValid={setValid} />}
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
  // UI4-12: below lg the 40 rules fold into a picker so the open rule is on screen, not a screen and a half down
  const wide = useMedia("(min-width: 1024px)");
  const [picking, setPicking] = useState(false);
  const current = items.find((r) => r.id === key);
  const listOpen = wide || !key || picking;
  useEffect(() => {
    if (!key && items.length) nav(`/admin/rules/${items.find((r) => r.id === "authority_matrix")?.id || items[0].id}`, { replace: true });
  }, [key, items, nav]);
  return (
    <div className="grid gap-4 lg:grid-cols-[240px_1fr]">
      <div className="card h-fit p-2">
        {!wide && key && current && (
          <button type="button" aria-expanded={picking} data-testid="rule-picker" onClick={() => setPicking((o) => !o)}
                  className="flex min-h-11 w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm font-semibold text-white">
            <span className="flex-1">{withoutFeatureIds(current.label)}</span>
            <span className="text-xs font-normal text-white/50">{picking ? "Close" : "Change rule"}</span>
            <ChevronDown size={16} aria-hidden className={picking ? "rotate-180" : ""} />
          </button>
        )}
        {listOpen && items.map((r) => (
          <button type="button" key={r.id} onClick={() => { setPicking(false); nav(`/admin/rules/${r.id}`); }}
                  className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition ${key === r.id ? "bg-jb/15 text-jb-soft" : "text-white/70 hover:bg-white/5"}`}>
            <span className="flex-1">{withoutFeatureIds(r.label)}</span>
            {r.placeholder && <span className="h-2 w-2 rounded-full bg-amber-400" title="Placeholder" />}
          </button>
        ))}
        {items.length === 0 && <div className="space-y-2 p-2" aria-busy="true">{[0, 1, 2, 3, 4, 5].map((i) => <div key={i} className="h-8 animate-pulse rounded-lg bg-white/5" />)}</div>}
        {listOpen && items.length > 0 && <p className="px-3 pb-2 pt-3 text-[11px] text-white/35"><span className="mr-1 inline-block h-2 w-2 rounded-full bg-amber-400" />awaiting JB Elite's rulebook</p>}
      </div>
      {key && roles.data && meta.data && (
        <Editor key={key} ruleKey={key} roles={roles.data.items} modules={meta.data.modules} onSaved={rules.reload} />
      )}
    </div>
  );
}
