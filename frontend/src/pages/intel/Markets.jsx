import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ExternalLink, RefreshCw, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { fmtCompact, fmtDate, fmtMoney, plural } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, label, useAction } from "@/components/biz";
import { COUNTRIES, useWriteBrief } from "./Briefs";

const KINDS = [
  { value: "", label: "All kinds" }, { value: "expansion", label: "Factory expansions" }, { value: "investment", label: "Investments" },
  { value: "technology", label: "New technologies" }, { value: "prospect", label: "Prospects" },
];
const TONE = { expansion: "blue", investment: "green", technology: "neutral", prospect: "amber" };

/** CMI-05 market trends from public sources and approved feeds (INT-09), CMI-06 markets and potential by country. */
export default function Markets() {
  const { can } = useAuth();
  const [sp] = useSearchParams();
  const highlight = sp.get("signal");
  const [kind, setKind] = useState("");
  const [country, setCountry] = useState("");
  const m = useApi("/intel/markets");
  const t = useApi("/intel/market-trends", { kind: kind || undefined, country: country || undefined, limit: 100 });
  const [run, busy] = useAction();
  const [write, writing] = useWriteBrief();
  useEffect(() => {
    if (highlight && t.data) document.getElementById(`signal-${highlight}`)?.scrollIntoView({ block: "center" });
  }, [highlight, t.data]);
  const refresh = async () => {
    const r = await run("feed", () => api.post("/intel/market-trends/refresh"), (res) => `Feed checked: ${plural(res.data.new, "new signal")}`);
    if (r) { t.reload(); m.reload(); }
  };
  const sources = t.data?.sources || [];
  return (
    <>
      <PageHeader title="Markets" sub="Customers, prospects, competitor units and estimated potential by country, and market news."
        actions={can("intel", "create") && <Button busy={writing} onClick={() => write("market", country)}><Sparkles size={15} /> Write market brief</Button>} />
      <Alert>{m.error || t.error}</Alert>
      <DataTable rows={m.data?.items} loading={m.loading} rowKey="country" empty="No market data yet."
        columns={[
          { key: "name", label: "Country", render: (r) => (<span className="flex flex-wrap items-center gap-2"><span className="text-white">{r.name}</span>{r.untapped && <Badge tone="amber">Untapped</Badge>}</span>) },
          { key: "customers", label: "Customers", render: (r) => <span className="tabular-nums">{r.customers}</span> },
          { key: "prospects", label: "Prospects", render: (r) => <span className="tabular-nums">{r.prospects}</span> },
          { key: "competitor_units", label: "Competitor units", render: (r) => <span className="tabular-nums">{r.competitor_units}</span> },
          { key: "our_share_pct", label: "Our share", render: (r) => (r.our_share_pct == null ? "-" : `${r.our_share_pct}%`) },
          { key: "signals", label: "News (12 mo)", render: (r) => <span className="tabular-nums">{r.signals}</span> },
          { key: "est_potential_php_minor", label: "Est. potential", render: (r) => <span className="whitespace-nowrap tabular-nums" title={fmtMoney(r.est_potential_php_minor, "PHP")}>{fmtCompact(r.est_potential_php_minor, "PHP")}</span> },
        ]} />
      {m.data && <p className="mt-2 text-xs text-white/45">Placeholder estimate until JB Elite sets its own: {m.data.formula}. Our share = our installed handlers against competitor units on record.</p>}
      <Card title="Market trends" className="mt-5"
        actions={<>
          <Select aria-label="Kind" className="w-48" value={kind} onChange={(e) => setKind(e.target.value)} options={KINDS} />
          <Select aria-label="Country filter" className="w-40" value={country} onChange={(e) => setCountry(e.target.value)} options={COUNTRIES} />
          {can("intel", "edit") && <Button variant="ghost" busy={busy === "feed"} onClick={refresh}><RefreshCw size={14} /> Check feeds</Button>}
        </>}>
        <p className="mb-3 text-xs text-white/50">Sources: {sources.map((s) => `${s.label}${s.licensed ? "" : " (unlicensed)"}`).join(", ") || "none"}. Licensed feeds are added once JB Elite approves them.</p>
        {!t.data?.items?.length ? <p className="text-sm text-white/45">No market signals match.</p> : (
          <ul className="divide-y divide-white/[0.06]" aria-label="Market signals">
            {t.data.items.map((s) => (
              <li key={s.id} id={`signal-${s.id}`} className={`py-3 ${s.id === highlight ? "-mx-2 rounded-lg bg-jb/10 px-2" : ""}`}>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={TONE[s.kind]}>{label(s.kind)}</Badge>
                  <span className="font-medium text-white">{s.title}</span>
                </div>
                <p className="mt-1 text-sm text-white/70">{s.summary}</p>
                <p className="mt-1 flex flex-wrap items-center gap-x-3 text-xs text-white/45">
                  <span>{s.company} · {s.country}</span><span>{fmtDate(s.at)}</span>
                  {s.est_value_minor ? <span>Est. {fmtMoney(s.est_value_minor, s.currency)}</span> : null}
                  {/^https?:\/\//i.test(s.url || "") && <a href={s.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-jb-soft hover:underline">Source <ExternalLink size={11} /></a>}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}
