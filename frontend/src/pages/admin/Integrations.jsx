// Control Room > Integrations (P14D, rebuilt in P16B): every outside service in one list. Open a card, follow the steps,
// paste the keys, Save and Test. Keys are saved encrypted on the server and only a masked preview comes back.
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { RefreshCw, Search } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { cn } from "@/lib/utils";
import { Alert, Button } from "@/components/ui";
import InfoTip from "@/components/ui/InfoTip";
import Card from "./integrations/Card";
import AddMcpServer from "./integrations/AddMcpServer";
import { tabClass } from "@/lib/tabs";
import { CATEGORY_ALL, summarize } from "./integrations/status";

function Skeleton() {
  return (
    <div className="space-y-3" role="status" aria-busy="true" aria-label="Loading integrations">
      {[0, 1, 2, 3].map((i) => <div key={i} className="h-[88px] animate-pulse rounded-2xl bg-ink-800" />)}
    </div>
  );
}

export default function Integrations() {
  const { data, loading, error, reload } = useApi("/admin/integrations");
  const [params, setParams] = useSearchParams();
  const [cat, setCat] = useState(CATEGORY_ALL);
  const [q, setQ] = useState("");
  const [overrides, setOverrides] = useState({}); // fresh status per card after a save or test, until the next refresh
  const [results, setResults] = useState({});
  const [tests, setTests] = useState({}); // key -> bump counter (refreshes that card's history)
  const [busy, setBusy] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const open = params.get("open");

  const items = useMemo(() => (data?.items || []).map((i) => overrides[i.key] || i), [data, overrides]);
  const sum = useMemo(() => summarize(items), [items]);
  const categories = useMemo(() => [CATEGORY_ALL, ...(data?.categories || []).filter((c) => items.some((i) => i.category === c))], [data, items]);
  const shown = useMemo(() => {
    const order = data?.categories || [];
    const needle = q.trim().toLowerCase();
    return items
      .filter((i) => cat === CATEGORY_ALL || i.category === cat)
      .filter((i) => !needle || `${i.name} ${i.blurb} ${i.category} ${i.key}`.toLowerCase().includes(needle))
      .map((i, idx) => ({ i, idx }))
      .sort((a, b) => order.indexOf(a.i.category) - order.indexOf(b.i.category) || a.idx - b.idx)
      .map(({ i }) => i);
  }, [items, cat, q, data]);

  const toggle = (key) => setParams((p) => { const n = new URLSearchParams(p); if (n.get("open") === key) n.delete("open"); else n.set("open", key); return n; }, { replace: true });
  const setStatus = (status) => setOverrides((o) => ({ ...o, [status.key]: status }));

  const test = async (it) => {
    setBusy(it.key);
    try {
      const { data: r } = await api.post(`/admin/integrations/${it.key}/test`);
      setStatus(r.status);
      setResults((x) => ({ ...x, [it.key]: { ...r.result, mock: r.result.mode === "mock" } }));
      setTests((t) => ({ ...t, [it.key]: (t[it.key] || 0) + 1 }));
    } catch (e) {
      toast.error("Could not run the test", { description: errorText(e) });
    } finally {
      setBusy(null);
    }
  };

  const refresh = async () => {
    setRefreshing(true);
    setOverrides({});
    await reload();
    setRefreshing(false);
  };

  if (error) return <Alert>{error}</Alert>;
  const mon = data?.monitoring;
  const parts = [`${sum.connected} connected`, sum.mock ? `${sum.mock} mock` : null, `${sum.toSetUp} to set up`].filter(Boolean);

  return (
    <div className="space-y-5">
      <section data-testid="integrations-summary" className="flex items-start justify-between gap-4 rounded-2xl border border-white/[0.05] bg-ink-800 p-5">
        <div className="min-w-0 flex-1">
          {data ? (
            <p className="text-xl font-semibold text-white">
              {parts.join(" · ")}
              {sum.failing > 0 && <span className="text-red-300">{` · ${sum.failing} failing`}</span>}
            </p>
          ) : <div className="h-7 w-56 animate-pulse rounded-lg bg-ink-700" />}
          <p className="mt-1 text-sm text-white/55">
            Open a card, follow the steps, paste the key and press Save. It takes effect within a few seconds.
            {mon && <span className="hidden sm:inline">{mon.enabled ? ` Checked automatically about every ${mon.interval_minutes} minutes, and super admins are alerted after ${mon.alert_after_failures} failed checks of a live connection.` : " Automatic checks are switched off."}</span>}
            {" "}<InfoTip size={13} text="Change the interval and alert threshold in Rules and approvals, rule 'Integration monitoring'. History is kept for 30 days. Keys you save here are encrypted and never shown in full." />
          </p>
        </div>
        <Button variant="ghost" className="shrink-0" onClick={refresh} disabled={refreshing || loading} aria-label="Refresh integrations">
          <RefreshCw size={16} className={cn(refreshing && "animate-spin")} /><span className="hidden sm:inline">Refresh</span>
        </Button>
      </section>

      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div role="tablist" aria-label="Integration categories" className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1 lg:pb-0">
          {categories.map((c) => (
            <button key={c} type="button" role="tab" aria-selected={cat === c} onClick={() => setCat(c)}
                    className={tabClass(cat === c, "shrink-0")}>
              {c}
            </button>
          ))}
        </div>
        <label className="relative block lg:w-64">
          <span className="sr-only">Search integrations</span>
          <Search size={16} aria-hidden className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-white/40" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search integrations" type="search" autoComplete="off"
                 className="h-10 w-full rounded-full border border-transparent bg-ink-700 pl-10 pr-4 text-sm text-white placeholder:text-white/40 transition focus-visible:border-jb focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb/30" />
        </label>
      </div>

      {cat === "MCP" && <AddMcpServer onAdded={async (card) => { await refresh(); setParams((p) => { const n = new URLSearchParams(p); n.set("open", card); return n; }, { replace: true }); }} />}

      {loading && !data ? <Skeleton /> : (
        <div className="space-y-3">
          {shown.map((it) => (
            <Card key={it.key} it={it} open={open === it.key} onToggle={() => toggle(it.key)} onStatus={setStatus} monitoring={mon}
                  testBusy={busy === it.key} onTest={test} result={results[it.key]} setResult={(r) => setResults((x) => ({ ...x, [it.key]: r }))}
                  refreshKey={tests[it.key]} onChanged={refresh} />
          ))}
          {shown.length === 0 && <p className="rounded-2xl bg-ink-800 p-6 text-center text-sm text-white/50">No integrations match. Try another word or pick All.</p>}
        </div>
      )}
    </div>
  );
}
