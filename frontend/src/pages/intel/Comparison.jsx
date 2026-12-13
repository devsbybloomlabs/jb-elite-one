import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Empty, PageHeader, Select } from "@/components/ui";
import { Card } from "@/components/biz";
import { Sources } from "./Briefs";
import { SkeletonRows } from "@/components/ui/Skeleton";

const fmt = (v) => (v == null ? "-" : typeof v === "number" ? v.toLocaleString() : v);

/** CMI-03: technical comparison sheet of our handler against a competitor model, with an AI summary. */
export default function Comparison() {
  const [sp, setSp] = useSearchParams();
  const ours = sp.get("ours") || "";
  const theirs = sp.get("theirs") || "";
  const { data: specs, error: specErr } = useApi("/intel/product-specs");
  const items = specs?.items || [];
  const ourModels = items.filter((s) => s.ours);
  const theirModels = items.filter((s) => !s.ours);
  // a link may name only their model: pick our counterpart
  useEffect(() => {
    if (!ours && theirs && items.length) {
      const t = theirModels.find((s) => s.model === theirs);
      if (t?.counterpart) setSp({ ours: t.counterpart, theirs }, { replace: true });
    } else if (!ours && !theirs && ourModels.length) {
      setSp({ ours: ourModels[0].model }, { replace: true });
    }
  }, [ours, theirs, items.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const { data: c, error, loading } = useApi(ours ? "/intel/comparison" : null, { ours, theirs: theirs || undefined });
  const pick = (k) => (e) => setSp({ ours, theirs, [k]: e.target.value, ...(k === "ours" ? { theirs: "" } : {}) });
  return (
    <>
      <PageHeader title="Comparison sheets" sub="Our handlers against competitor models, spec by spec, with a summary for the sales team." />
      <Alert>{specErr}</Alert>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Select label="Our model" className="w-full sm:w-52" value={ours} onChange={pick("ours")} options={ourModels.map((s) => ({ value: s.model, label: `${s.brand} ${s.model}` }))} />
        <Select label="Competitor model" className="w-full sm:w-60" value={theirs || c?.theirs?.model || ""} onChange={pick("theirs")} placeholder="Choose a model"
          options={theirModels.map((s) => ({ value: s.model, label: `${s.brand} ${s.model}${s.counterpart ? ` (vs ${s.counterpart})` : ""}` }))} />
      </div>
      <Alert>{error}</Alert>
      {loading && !c ? <SkeletonRows rows={3} /> : c && (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
          <Card title={`${c.ours.brand} ${c.ours.model} vs ${c.theirs.brand} ${c.theirs.model}`}>
            {c.placeholder && <p className="mb-3 text-xs text-amber-300">Placeholder specs until JB Elite confirms the figures.</p>}
            <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Spec table">
              <table className="w-full text-left text-sm">
                <thead><tr className="border-b border-white/[0.06] text-xs uppercase tracking-wide text-white/40">
                  <th className="py-2 pr-3 font-semibold">Spec</th><th className="py-2 pr-3 font-semibold">{c.ours.model}</th><th className="py-2 pr-3 font-semibold">{c.theirs.model}</th><th className="py-2 font-semibold">Better</th>
                </tr></thead>
                <tbody>
                  {c.rows.map((r) => (
                    <tr key={r.key} className="border-b border-white/[0.04]">
                      <td className="py-2 pr-3 text-white/70">{r.label}</td>
                      <td className={`py-2 pr-3 tabular-nums ${r.better === "ours" ? "font-semibold text-emerald-300" : "text-white"}`}>{fmt(r.ours)}</td>
                      <td className={`py-2 pr-3 tabular-nums ${r.better === "theirs" ? "font-semibold text-amber-300" : "text-white"}`}>{fmt(r.theirs)}</td>
                      <td className="py-2">{r.better === "ours" ? <Badge tone="green">Ours</Badge> : r.better === "theirs" ? <Badge tone="amber">Theirs</Badge> : r.better === "equal" ? <Badge>Level</Badge> : <span className="text-white/30">-</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          <Card title="AI summary">
            <p className="text-sm text-white/85">{c.summary}</p>
            {c.talking_points.length > 0 && (
              <>
                <p className="mb-1 mt-4 text-xs font-semibold uppercase tracking-wide text-white/40">Talking points</p>
                <ul className="list-disc space-y-1 pl-5 text-sm text-white/80">{c.talking_points.map((t) => <li key={t}>{t}</li>)}</ul>
              </>
            )}
            <Sources items={c.sources} />
          </Card>
        </div>
      )}
    </>
  );
}
