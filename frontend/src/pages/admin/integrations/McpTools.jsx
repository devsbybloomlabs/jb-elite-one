// P26C: what JB AI may use from a connected MCP server. Lists the tools the server offered (from the last Test),
// lets an admin switch one off, mark it as reading or changing data, or make the whole server read-only.
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { RefreshCw, Trash2 } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { Switch } from "@/components/ui/shadcn/switch";
import { useConfirm } from "@/components/biz";

export default function McpTools({ it, refreshKey, onRemoved }) {
  const key = it.key.replace(/^mcp_/, "");
  const [data, setData] = useState(null);
  const [policy, setPolicy] = useState(null);
  const [busy, setBusy] = useState(false);
  const [confirmUi, ask] = useConfirm();
  const load = useCallback((refresh = false) => api.get(`/admin/mcp/servers/${key}/tools`, { params: { refresh } })
    .then((r) => { setData(r.data); setPolicy(r.data.policy); })
    .catch((e) => toast.error(errorText(e))), [key]);
  useEffect(() => { load(false); }, [load, refreshKey]);

  const dirty = data && policy && JSON.stringify(policy) !== JSON.stringify(data.policy);
  const kindOf = (t) => policy.kinds[t.name] || (t.forced ? t.forced : t.write ? "write" : "read");
  const toggleKind = (t) => setPolicy((p) => ({ ...p, kinds: { ...p.kinds, [t.name]: kindOf(t) === "write" ? "read" : "write" } }));
  const toggleAllow = (t, on) => setPolicy((p) => ({ ...p, denied: on ? p.denied.filter((n) => n !== t.name) : [...p.denied, t.name] }));
  const save = async () => {
    setBusy(true);
    try { const r = await api.put(`/admin/mcp/servers/${key}/policy`, policy); setData(r.data); setPolicy(r.data.policy); toast.success("Saved. JB AI uses it within a minute."); }
    catch (e) { toast.error(errorText(e)); } finally { setBusy(false); }
  };
  const remove = () => ask({ title: `Remove ${it.name}?`, text: "JB AI stops using its tools and the saved address and key are deleted.", action: "Remove server", keep: "Keep it", hold: true }, async () => {
    try { await api.delete(`/admin/mcp/servers/${key}`); toast.success("Server removed"); onRemoved?.(); } catch (e) { toast.error(errorText(e)); }
  });

  return (
    <div className="rounded-2xl bg-ink-900/60 p-4 sm:p-5" data-testid={`mcp-tools-${key}`}>
      {confirmUi}
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="text-xs font-semibold uppercase tracking-[0.14em] text-white/45">Tools JB AI can use</h3>
        {data && <span className="text-sm text-white/55">{data.tools.length} offered</span>}
        <div className="ml-auto flex items-center gap-2">
          <Button variant="ghost" onClick={() => load(true)} aria-label="Refresh tools"><RefreshCw size={15} aria-hidden /> Refresh</Button>
          {!it.builtin && key !== "connect" && key !== "m365" && <Button variant="ghost" onClick={remove} aria-label="Remove server"><Trash2 size={15} aria-hidden /> Remove</Button>}
        </div>
      </div>
      {!data && <SkeletonRows rows={3} className="mt-3" />}
      {data && !data.ok && <p className="mt-3 text-sm text-white/55">{data.error === "Switched off" ? "This server is switched off. Set Mode to mock or live and press Save." : `No tools yet: ${data.error}. Check the address and key, then press Test.`}</p>}
      {data?.ok && policy && (
        <>
          <label className="mt-3 flex items-center gap-3 text-sm text-white/80">
            <Switch checked={policy.read_only} onCheckedChange={(v) => setPolicy({ ...policy, read_only: v })} aria-label="Read-only server" />
            Read only: hide every tool that changes data
          </label>
          <ul className="mt-3 divide-y divide-white/[0.05]">
            {data.tools.map((t) => {
              const on = !policy.denied.includes(t.name);
              const k = kindOf(t);
              return (
                <li key={t.name} className="flex items-center gap-3 py-2.5" data-testid="mcp-tool-row">
                  <Switch checked={on} onCheckedChange={(v) => toggleAllow(t, v)} aria-label={`Allow ${t.name}`} />
                  <div className={cn("min-w-0 flex-1", !on && "opacity-50")}>
                    <p className="truncate font-mono text-[13px] text-white">{key}.{t.name}</p>
                    <p className="truncate text-xs text-white/50">{t.description}</p>
                  </div>
                  <button type="button" onClick={() => toggleKind(t)} disabled={!on} title="Click to switch between reading and changing data"
                          className={cn("shrink-0 rounded-full px-2.5 py-1 text-[11px] font-bold transition active:scale-95", k === "write" ? "bg-amber-400/15 text-amber-300" : "bg-emerald-400/15 text-emerald-300")}>
                    {k === "write" ? "Asks to confirm" : "Reads"}
                  </button>
                </li>
              );
            })}
          </ul>
          <div className="mt-3 flex items-center gap-3">
            <Button onClick={save} busy={busy} disabled={!dirty}>Save tool choices</Button>
            <p className="text-xs text-white/45">Reads run at once. Anything marked Asks to confirm waits for the person's OK in JB AI.</p>
          </div>
        </>
      )}
    </div>
  );
}
