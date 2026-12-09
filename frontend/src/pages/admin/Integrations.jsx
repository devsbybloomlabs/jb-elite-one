import { useState } from "react";
import { toast } from "sonner";
import {
  Bell, Building2, Cpu, Database, Coins, Inbox, Info, Map as MapIcon, Mail, MessageSquare, Megaphone, Mic, Plug,
  Sparkles, TrendingUp, Truck, Wallet,
} from "lucide-react";
import { api, errorText } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button } from "@/components/ui";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/shadcn/sheet";

const ICONS = {
  mail: Mail, message: MessageSquare, megaphone: Megaphone, sparkles: Sparkles, bank: Building2, coins: Coins, wallet: Wallet,
  truck: Truck, trending: TrendingUp, cpu: Cpu, mic: Mic, map: MapIcon, database: Database, inbox: Inbox, bell: Bell, plug: Plug,
};

const HEALTH = {
  healthy: { label: "Healthy", tone: "green", dot: "bg-emerald-400" },
  mock: { label: "Mock", tone: "blue", dot: "bg-jb-soft" },
  degraded: { label: "Check failed", tone: "amber", dot: "bg-amber-400" },
  failing: { label: "Failing", tone: "red", dot: "bg-red-400" },
  off: { label: "Not set up", tone: "neutral", dot: "bg-white/30" },
  unknown: { label: "Not checked yet", tone: "neutral", dot: "bg-white/30" },
};

// Plain "i" tip with a native tooltip; swap for the shared InfoTip once the glossary work lands.
function Tip({ text }) {
  return (
    <span title={text} aria-label={text} role="img" className="inline-flex cursor-help align-middle text-white/35">
      <Info size={13} />
    </span>
  );
}

function Spark({ points }) {
  if (!points || points.length < 2) return <span className="text-xs text-white/30">no history yet</span>;
  const max = Math.max(...points, 1);
  const w = 96, h = 24;
  const d = points.map((p, i) => `${i === 0 ? "M" : "L"}${((i / (points.length - 1)) * w).toFixed(1)},${(h - 2 - (p / max) * (h - 4)).toFixed(1)}`).join(" ");
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Recent check latency" className="text-jb-soft">
      <path d={d} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}

const where = (name) => (name.startsWith("REACT_APP_") ? "frontend/.env" : "backend/.env");
const pct = (v) => (v == null ? "n/a" : `${v}%`);

function Card({ it, onTest, testing, onOpen }) {
  const Icon = ICONS[it.icon] || Plug;
  const h = HEALTH[it.health] || HEALTH.unknown;
  const last = it.last_check;
  return (
    <div className="flex flex-col gap-3 rounded-2xl bg-ink-800 p-4" data-testid={`integration-${it.key}`}>
      <div className="flex items-start gap-3">
        <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-white/5 text-jb-soft"><Icon size={18} /></div>
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold text-white">{it.name}</p>
          <p className="text-xs text-white/50">{it.blurb}</p>
        </div>
        <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${h.dot}`} aria-hidden />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={h.tone}>{h.label}</Badge>
        {it.mode === "live" && <Badge tone="green">live mode</Badge>}
        {it.mode === "mock" && <Tip text="Mock mode runs the built-in stand-in, so a green check proves our code works, not that the outside service does." />}
      </div>
      <dl className="grid grid-cols-3 gap-2 text-xs">
        <div><dt className="text-white/40">Uptime 24h <Tip text="Share of checks in the last 24 hours that passed." /></dt><dd className="font-medium text-white">{pct(it.uptime_24h)}</dd></div>
        <div><dt className="text-white/40">Uptime 7d</dt><dd className="font-medium text-white">{pct(it.uptime_7d)}</dd></div>
        <div><dt className="text-white/40">Avg latency</dt><dd className="font-medium text-white">{it.avg_latency_ms == null ? "n/a" : `${it.avg_latency_ms} ms`}</dd></div>
      </dl>
      <div className="flex items-center justify-between gap-2">
        <Spark points={it.sparkline} />
        <p className="text-right text-xs text-white/40">{last ? `Checked ${fmtDateTime(last.at)}` : "Never checked"}</p>
      </div>
      {last && <p className={`text-xs ${last.ok ? "text-white/50" : "text-red-300"}`}>{last.detail}</p>}
      {it.inbound && (
        <p className="text-xs text-white/50">
          {it.inbound.label}: {it.inbound.last_received ? `last ${fmtDateTime(it.inbound.last_received)}` : "none yet"}, {it.inbound.count_24h} in 24h
        </p>
      )}
      <ul className="space-y-0.5 text-xs" aria-label="Settings checklist">
        {it.config.length === 0 && <li className="text-white/40">No settings needed.</li>}
        {it.config.map((c) => (
          <li key={c.name} className="flex items-center justify-between gap-2">
            <span className="truncate font-mono text-white/70">{c.name}</span>
            <span className={c.set ? "text-emerald-300" : it.mode === "mock" ? "text-white/40" : "text-amber-300"}>{c.set ? "set" : `unset (${where(c.name)})`}</span>
          </li>
        ))}
      </ul>
      <div className="mt-auto flex gap-2 pt-1">
        <Button busy={testing} onClick={() => onTest(it)}>Test now</Button>
        <Button variant="ghost" onClick={() => onOpen(it)}>History and setup</Button>
      </div>
    </div>
  );
}

function Drawer({ it, onClose }) {
  const { data, loading } = useApi(it ? `/admin/integrations/${it.key}/history` : null);
  return (
    <Sheet open={!!it} onOpenChange={(o) => !o && onClose()}>
      <SheetContent side="right" className="w-full overflow-y-auto border-white/[0.06] bg-ink-800 text-white sm:max-w-md">
        {it && (
          <>
            <SheetTitle className="text-white">{it.name}</SheetTitle>
            <SheetDescription className="text-white/50">{it.category}</SheetDescription>
            <h3 className="mt-5 text-sm font-semibold">Setup guide</h3>
            <p className="mt-1 text-sm leading-relaxed text-white/70">{it.docs}</p>
            <h3 className="mt-5 text-sm font-semibold">Check history</h3>
            {loading && <p className="mt-2 text-sm text-white/40">Loading...</p>}
            {data && data.items.length === 0 && <p className="mt-2 text-sm text-white/40">No checks yet. Press Test now.</p>}
            <ul className="mt-2 space-y-1.5">
              {(data?.items || []).map((r) => (
                <li key={r.at + r.by} className="rounded-xl bg-ink-900 px-3 py-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <Badge tone={r.skipped ? "neutral" : r.ok ? "green" : "red"}>{r.skipped ? "skipped" : r.ok ? "passed" : "failed"}</Badge>
                    <span className="text-white/40">{fmtDateTime(r.at)} · {r.latency_ms} ms · {r.mode} · {r.by}</span>
                  </div>
                  <p className="mt-1 text-white/60">{r.detail}</p>
                </li>
              ))}
            </ul>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

export default function Integrations() {
  const { data, loading, error, reload } = useApi("/admin/integrations");
  const [testing, setTesting] = useState(null);
  const [open, setOpen] = useState(null);

  const test = async (it) => {
    setTesting(it.key);
    try {
      const { data: r } = await api.post(`/admin/integrations/${it.key}/test`);
      const res = r.result;
      const label = it.mode === "mock" ? " (mock)" : "";
      if (res.skipped) toast.warning(`${it.name} is not set up`, { description: res.detail });
      else if (res.ok) toast.success(`${it.name} passed${label}`, { description: `${res.detail} (${res.latency_ms} ms)` });
      else toast.error(`${it.name} failed`, { description: res.detail });
      reload();
    } catch (e) {
      toast.error("Could not run the test", { description: errorText(e) });
    } finally {
      setTesting(null);
    }
  };

  if (error) return <Alert>{error}</Alert>;
  if (loading && !data) return <p className="text-sm text-white/40">Loading integrations...</p>;
  const s = data.summary;
  const parts = [[s.healthy, "healthy"], [s.mock, "mock"], [s.failing, "failing"], [s.degraded, "with a failed check"], [s.off, "not set up"], [s.unknown, "not checked yet"]]
    .filter(([n]) => n > 0).map(([n, l]) => `${n} ${l}`);
  const mon = data.monitoring;

  return (
    <div className="space-y-6">
      <div className="rounded-2xl bg-ink-800 p-4" data-testid="integrations-summary">
        <p className="text-lg font-semibold text-white">{parts.join(", ")}</p>
        <p className="mt-1 text-xs text-white/50">
          {mon.enabled ? `Checked automatically about every ${mon.interval_minutes} minutes. Super admins are alerted after ${mon.alert_after_failures} failed checks of a live connection.` : "Automatic checks are switched off."}
          {" "}<Tip text="Change the interval and alert threshold in Rules and approvals, rule 'Integration monitoring'. History is kept for 30 days." />
        </p>
      </div>
      {data.categories.map((cat) => {
        const items = data.items.filter((i) => i.category === cat);
        if (!items.length) return null;
        return (
          <section key={cat} aria-label={cat}>
            <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-white/50">{cat}</h2>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {items.map((it) => <Card key={it.key} it={it} onTest={test} testing={testing === it.key} onOpen={setOpen} />)}
            </div>
          </section>
        );
      })}
      <Drawer it={open} onClose={() => setOpen(null)} />
    </div>
  );
}
