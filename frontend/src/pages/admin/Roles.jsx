import { useEffect, useState } from "react";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { toast } from "sonner";
import { Alert, Badge, Button, Input } from "@/components/ui";
import { Checkbox } from "@/components/ui/shadcn/checkbox";
import { SkeletonRows } from "@/components/ui/Skeleton";

/** Module x action permission grid (PLT-02). */
export default function Roles() {
  const roles = useApi("/admin/roles");
  const meta = useApi("/meta/modules");
  const [sel, setSel] = useState(null);
  const [perms, setPerms] = useState({});
  const [mfa, setMfa] = useState(false);
  const [msg, setMsg] = useState({});
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState(null);

  const role = roles.data?.items.find((r) => r.id === sel);
  useEffect(() => {
    if (!sel && roles.data?.items.length) setSel(roles.data.items[0].id);
  }, [roles.data, sel]);
  useEffect(() => {
    if (role) { setPerms(role.permissions || {}); setMfa(!!role.mfa_required); setMsg({}); }
  }, [role]);

  if (!roles.data || !meta.data) return <SkeletonRows rows={3} />;
  const { modules, actions } = meta.data;
  const has = (m, a) => (perms[m] || []).includes(a) || (perms[m] || []).includes("*") || (perms["*"] || []).includes(a) || (perms["*"] || []).includes("*");
  const dirty = !!role && (JSON.stringify(perms) !== JSON.stringify(role.permissions || {}) || mfa !== !!role.mfa_required);
  const wildcard = (m, a) => !(perms[m] || []).includes(a) && has(m, a);
  const toggle = (m, a) => {
    const cur = new Set((perms[m] || []).filter((x) => x !== "*"));
    if ((perms[m] || []).includes("*")) actions.forEach((x) => cur.add(x));
    cur.has(a) ? cur.delete(a) : cur.add(a);
    setPerms({ ...perms, [m]: [...cur] });
  };
  const save = async () => {
    if (busy) return;
    setBusy("save");
    try {
      await api.patch(`/admin/roles/${sel}`, { permissions: perms, mfa_required: mfa });
      setMsg({});
      toast.success("Role saved", { description: "Users with this role see the change on their next page load." });
      roles.reload();
    } catch (e) { setMsg({ err: errorText(e) }); } finally { setBusy(null); }
  };
  const create = async (e) => {
    e.preventDefault();
    if (busy) return;
    setBusy("create");
    try {
      const r = await api.post("/admin/roles", { name: newName, permissions: {} });
      setNewName("");
      await roles.reload();
      setSel(r.data.id);
    } catch (e2) { setMsg({ err: errorText(e2) }); } finally { setBusy(null); }
  };

  return (
    <div className="grid gap-4 lg:grid-cols-[220px_1fr]">
      <div className="card p-2">
        {roles.data.items.map((r) => (
          <button type="button" key={r.id} onClick={() => setSel(r.id)}
                  className={`block w-full rounded-lg px-3 py-2 text-left text-sm transition ${sel === r.id ? "bg-jb/15 text-jb-soft" : "text-white/70 hover:bg-white/5"}`}>
            {r.name}
          </button>
        ))}
        <form onSubmit={create} className="mt-2 flex gap-1 border-t border-white/[0.06] p-1 pt-3">
          <Input aria-label="New role name" placeholder="New role name" required value={newName} onChange={(e) => setNewName(e.target.value)} />
          <Button type="submit" variant="ghost" busy={busy === "create"}>Add</Button>
        </form>
      </div>
      {role && (
        <div className="card p-4">
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <h2 className="font-semibold">{role.name}</h2>
            {role.system && <Badge tone="amber">system role, locked</Badge>}
            <label className="ml-auto flex items-center gap-2 text-sm text-white/70">
              <Checkbox checked={mfa} onCheckedChange={(v) => setMfa(v === true)} /> Require MFA
            </label>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-sm">
              <thead><tr className="text-xs uppercase tracking-wide text-white/40">
                <th className="py-2 text-left font-semibold">Module</th>
                {actions.map((a) => <th key={a} className="py-2 text-center font-semibold">{a}</th>)}
              </tr></thead>
              <tbody>
                {modules.map((m) => (
                  <tr key={m.key} className="border-t border-white/[0.04]">
                    <td className="py-2 pr-3 text-white/80">{m.label}</td>
                    {actions.map((a) => (
                      <td key={a} className="py-2">
                        <div className="flex justify-center">
                          <Checkbox aria-label={`${m.label} ${a}`} disabled={role.system} checked={has(m.key, a)}
                                    title={wildcard(m.key, a) ? "Granted by an all-modules rule" : undefined}
                                    onCheckedChange={() => toggle(m.key, a)} />
                        </div>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div data-sticky-bottom className="sticky bottom-0 -mx-4 -mb-4 mt-4 space-y-2 rounded-b-card bg-ink-800 px-4 py-3">
            <Alert>{msg.err}</Alert>
            <Alert kind="info">{msg.ok}</Alert>
            {!role.system && (
              <div className="flex items-center gap-3">
                <Button onClick={save} busy={busy === "save"} disabled={!dirty}>Save role</Button>
                <span className="text-sm text-white/55" role="status">{dirty ? "You have unsaved changes." : "No changes."}</span>
                {dirty && <Button variant="ghost" onClick={() => { setPerms(role.permissions || {}); setMfa(!!role.mfa_required); }}>Discard changes</Button>}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
