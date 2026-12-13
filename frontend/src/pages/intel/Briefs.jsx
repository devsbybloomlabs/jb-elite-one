import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { FileText, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime, plural } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Empty, PageHeader, Select } from "@/components/ui";
import { Card, Status, useAction } from "@/components/biz";
import { SkeletonRows } from "@/components/ui/Skeleton";

const KINDS = [
  { value: "competitor", label: "Competitor" },
  { value: "market", label: "Market" },
  { value: "targets", label: "Target accounts" },
];
export const COUNTRIES = [
  { value: "", label: "All countries" }, { value: "PH", label: "Philippines" }, { value: "TH", label: "Thailand" },
  { value: "SG", label: "Singapore" }, { value: "MY", label: "Malaysia" }, { value: "VN", label: "Vietnam" },
  { value: "ID", label: "Indonesia" },
];

/** Citations: each source opens the record it came from. */
export function Sources({ items, title = "Sources" }) {
  if (!items?.length) return null;
  return (
    <div className="mt-3">
      <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-white/40">{title}</p>
      <ul className="flex flex-wrap gap-1.5" aria-label={title}>
        {items.map((s) => (
          <li key={`${s.type}-${s.id}`}>
            <Link to={s.link} className="inline-flex max-w-[22rem] items-center gap-1 truncate rounded-full bg-white/5 px-2.5 py-1 text-xs text-jb-soft hover:bg-white/10 hover:underline">
              <span className="text-white/40">{s.type.replace(/_/g, " ")}</span> {s.label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Starts a brief and opens it. Used from the competitor, markets and targets pages too. */
export function useWriteBrief() {
  const nav = useNavigate();
  const [run, busy] = useAction();
  const write = async (kind, ref) => {
    const r = await run("brief", () => api.post("/intel/briefs", { kind, ref: ref || null }),
      (res) => (res.data.status === "published" ? "Brief ready" : "Brief written; waiting for a manager's review"));
    if (r) nav(`/intel/briefs?id=${r.data.id}`);
  };
  return [write, busy === "brief"];
}

function BriefView({ id }) {
  const { data: b, error, loading } = useApi(id ? `/intel/briefs/${id}` : null);
  if (!id) return <Empty>Choose a brief, or write a new one.</Empty>;
  if (error) return <Alert>{error}</Alert>;
  if (loading || !b) return <SkeletonRows rows={4} label="Loading brief" />;
  return (
    <article aria-label="Brief">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold text-white">{b.title}</h2>
        <Status value={b.status} />
      </div>
      <p className="mb-4 text-sm text-white/70">{b.summary}</p>
      {b.status === "in_review" && <Alert kind="info">The AI was not confident enough to publish this alone. A sales manager reviews it in AI reviews.</Alert>}
      <div className="space-y-5">
        {b.sections.map((s) => (
          <section key={s.heading}>
            <h3 className="mb-1 text-sm font-semibold text-white">{s.heading}</h3>
            <BriefBody text={s.body} />
            <Sources items={s.sources} title={`Sources for ${s.heading}`} />
          </section>
        ))}
      </div>
      <p className="mt-5 text-xs text-white/40">By {b.created_by?.name} on {fmtDateTime(b.at)}. {plural(b.sources.length, "source record")}. Figures come from JB Elite data and the market feed; the AI only writes the wording.</p>
    </article>
  );
}

/** A section's text as a list when it is a run of cited facts ("... [S1]. #2 ... [S2]."), else one paragraph. */
function BriefBody({ text }) {
  const parts = String(text || "").split(/\n+|(?<=\]\.)\s+/).map((x) => x.trim()).filter(Boolean);
  if (parts.length < 2) return <p className="text-sm leading-relaxed text-white/75">{text}</p>;
  return (
    <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-white/75">
      {parts.map((x, i) => <li key={i}>{x.replace(/^[-•]\s*/, "")}</li>)}
    </ul>
  );
}

/** AI-04 Market Research Analyst: competitor, market and target-account briefs with citations. */
export default function Briefs() {
  const { can } = useAuth();
  const [sp, setSp] = useSearchParams();
  const id = sp.get("id");
  const [kind, setKind] = useState("competitor");
  const [ref, setRef] = useState("");
  const { data: comps } = useApi("/intel/competitors");
  const { data, error, loading, reload } = useApi("/intel/briefs", { limit: 50 });
  const [write, writing] = useWriteBrief();
  useEffect(() => { setRef(""); }, [kind]);
  const firstId = useRef(id);
  useEffect(() => { // a new brief opened (id changed): refresh the list; useApi already loaded it on mount
    if (id !== firstId.current) { firstId.current = id; reload(); }
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {  // on a wide screen the newest brief opens at once, so the reading pane is never empty
    if (!id && data?.items?.length && window.matchMedia?.("(min-width: 1024px)").matches) setSp({ id: data.items[0].id }, { replace: true });
  }, [id, data]); // eslint-disable-line react-hooks/exhaustive-deps
  const compOpts = (comps?.items || []).map((c) => ({ value: c.id, label: c.name }));
  return (
    <>
      <PageHeader title="Market research briefs" sub="The AI analyst writes briefs from competitor, market and visit data. Every statement links to its source record." />
      <Alert>{error}</Alert>
      {can("intel", "create") && (
        <Card title="Write a brief" className="mb-4">
          <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); write(kind, ref); }}>
            <Select label="Brief type" className="w-full sm:w-48" value={kind} onChange={(e) => setKind(e.target.value)} options={KINDS} />
            {kind === "competitor"
              ? <Select label="Competitor" className="w-full sm:w-64" value={ref} onChange={(e) => setRef(e.target.value)}
                  placeholder="Choose a competitor" options={compOpts} />
              : <Select label="Country" className="w-full sm:w-48" value={ref} onChange={(e) => setRef(e.target.value)} options={COUNTRIES} />}
            <Button type="submit" busy={writing} disabled={kind === "competitor" && !ref}><Sparkles size={15} /> Write brief</Button>
          </form>
        </Card>
      )}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
        <Card title="Briefs">
          {loading && !data ? <SkeletonRows rows={3} /> : !data?.items?.length ? <Empty>No briefs yet.</Empty> : (
            <ul className="-mx-2 space-y-1" aria-label="Briefs list">
              {data.items.map((b) => (
                <li key={b.id}>
                  <button type="button" onClick={() => setSp({ id: b.id })} aria-current={b.id === id || undefined}
                    className={`w-full rounded-lg px-2 py-2 text-left text-sm transition hover:bg-white/5 ${b.id === id ? "bg-white/[0.07]" : ""}`}>
                    <span className="flex items-center gap-2 text-white"><FileText size={14} className="shrink-0 text-jb-soft" /><span className="truncate">{b.title}</span></span>
                    <span className="mt-0.5 flex items-center gap-2 text-xs text-white/50">{fmtDateTime(b.at)}{b.status !== "published" && <Badge tone="amber">{b.status.replace("_", " ")}</Badge>}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card><BriefView id={id} /></Card>
      </div>
    </>
  );
}
