import { useState } from "react";
import { Link } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { fmtCompact, fmtMoney, plural } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Empty, PageHeader, Select } from "@/components/ui";
import { Card } from "@/components/biz";
import { COUNTRIES, Sources, useWriteBrief } from "./Briefs";
import { SkeletonRows } from "@/components/ui/Skeleton";

/** CMI-07: competitor accounts and products to target, ranked, each with a penetration plan. */
export default function Targets() {
  const { can } = useAuth();
  const [country, setCountry] = useState("");
  const [competitor, setCompetitor] = useState("");
  const comps = useApi("/intel/competitors");
  const { data, error, loading } = useApi("/intel/targets", { country: country || undefined, competitor_id: competitor || undefined, limit: 25 });
  const [write, writing] = useWriteBrief();
  return (
    <>
      <PageHeader title="Target accounts" sub="Competitor accounts ranked by installed units, age, recent changes, visit notes and market news, with a plan for each."
        actions={can("intel", "create") && <Button busy={writing} onClick={() => write("targets", country)}><Sparkles size={15} /> Write targets brief</Button>} />
      <Alert>{error}</Alert>
      <div className="mb-4 flex flex-wrap items-end gap-2">
        <Select aria-label="Country" className="w-full sm:w-44" value={country} onChange={(e) => setCountry(e.target.value)} options={COUNTRIES} />
        <Select aria-label="Competitor" className="w-full sm:w-60" value={competitor} onChange={(e) => setCompetitor(e.target.value)}
          options={[{ value: "", label: "All competitors" }, ...(comps.data?.items || []).map((c) => ({ value: c.id, label: c.name }))]} />
        {data && <p className="pb-2 text-xs text-white/55" role="status">{plural(data.items.length, "account")}. Ranking weights are placeholders.</p>}
      </div>
      {loading && !data ? <SkeletonRows rows={3} /> : !data?.items?.length ? <Card><Empty>No competitor accounts match.</Empty></Card> : (
        <ol className="space-y-3" aria-label="Ranked target accounts">
          {data.items.map((r) => (
            <li key={r.account_key} className="card p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2 text-base font-semibold text-white">
                    <span className="tabular-nums text-jb-soft">#{r.rank}</span>
                    {r.customer_code ? <Link to={r.link} className="hover:underline">{r.customer_name}</Link> : r.customer_name}
                    {r.prospect && <Badge tone="blue">Prospect</Badge>}
                    <span className="text-xs font-normal text-white/45">{r.country}</span>
                  </div>
                  <p className="mt-0.5 text-sm text-white/70">{plural(r.units, "unit")}: {r.models.join(", ")}{r.our_model ? ` · offer ${r.our_model}` : ""}</p>
                </div>
                <div className="text-right text-sm">
                  <p className="text-white">Score <span className="tabular-nums font-semibold">{r.score}</span></p>
                  <p className="text-xs text-white/50" title={fmtMoney(r.est_value_php_minor, "PHP")}>Est. {fmtCompact(r.est_value_php_minor, "PHP")}</p>
                </div>
              </div>
              <p className="mt-2 text-xs text-white/50">Why: {r.reasons.join("; ")}</p>
              <p className="mb-1 mt-3 text-xs font-semibold uppercase tracking-wide text-white/40">Penetration plan</p>
              <ol className="list-decimal space-y-0.5 pl-5 text-sm text-white/80">{r.plan.map((p) => <li key={p}>{p}</li>)}</ol>
              {r.our_model && <Link to={`/intel/comparison?ours=${r.our_model}&theirs=${r.model}`} className="mt-2 inline-block text-xs text-jb-soft hover:underline">Open the {r.our_model} vs {r.model} comparison sheet</Link>}
              <Sources items={r.sources} title={`Evidence for ${r.customer_name}`} />
            </li>
          ))}
        </ol>
      )}
    </>
  );
}
