import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Pencil, Sparkles } from "lucide-react";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Empty, PageHeader } from "@/components/ui";
import { Card, KeyVals } from "@/components/biz";
import { CompetitorForm } from "./Competitors";
import { Sources, useWriteBrief } from "./Briefs";
import { SkeletonRows } from "@/components/ui/Skeleton";

function List({ items, empty }) {
  if (!items?.length) return <p className="text-sm text-white/45">{empty}</p>;
  return <ul className="list-disc space-y-1 pl-5 text-sm text-white/80">{items.map((x) => <li key={x}>{x}</li>)}</ul>;
}

/** CMI-04: strengths, weaknesses, pricing, performance and installed units of one competitor. */
export default function CompetitorDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const { data: a, error, loading, reload } = useApi(`/intel/competitors/${id}/analysis`);
  const [editing, setEditing] = useState(false);
  const [write, writing] = useWriteBrief();
  if (error) return <Alert>{error}</Alert>;
  if (loading && !a) return <SkeletonRows rows={3} />;
  if (!a) return null;
  const c = a.competitor;
  return (
    <>
      <Link to="/intel/competitors" className="mb-3 inline-flex items-center gap-1 text-xs text-white/50 hover:text-white"><ArrowLeft size={13} /> Competitors</Link>
      <PageHeader title={c.name} sub={`${c.brands.join(", ")}${c.hq_country ? ` · HQ ${c.hq_country}` : ""} · competitor analysis`}
        actions={<>
          {can("intel", "edit") && <Button variant="ghost" onClick={() => setEditing(true)}><Pencil size={14} /> Edit</Button>}
          {can("intel", "create") && <Button busy={writing} onClick={() => write("competitor", id)}><Sparkles size={15} /> Write brief</Button>}
        </>} />
      <Card className="mb-4">
        <KeyVals items={[
          ["Installed units", a.installed.units], ["Accounts", a.installed.accounts],
          ["Units replaced", a.performance.replaced_units], ["Countries", a.installed.by_country.map((r) => `${r.country} ${r.units}`).join(", ") || "-"],
        ]} />
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Strengths"><List items={a.strengths} empty="None recorded." /></Card>
        <Card title="Weaknesses"><List items={a.weaknesses} empty="None recorded." /></Card>
        <Card title="Pricing"><p className="text-sm text-white/80">{a.pricing || "No pricing information yet."}</p></Card>
        <Card title="Equipment performance">
          <p className="text-sm text-white/80">{a.performance.notes || "No performance notes yet."}</p>
          {a.performance.tickets.length > 0 && (
            <>
              <p className="mb-1 mt-3 text-xs font-semibold uppercase tracking-wide text-white/40">Service tickets mentioning them</p>
              <ul className="space-y-1 text-sm">
                {a.performance.tickets.map((t) => (
                  <li key={t.id}><Link to={`/service/tickets/${t.id}`} className="text-jb-soft hover:underline">{t.number}</Link> <span className="text-white/70">{t.subject} · {t.customer_name}</span></li>
                ))}
              </ul>
            </>
          )}
        </Card>
        <Card title="Installed units by model">
          {!a.installed.by_model.length ? <Empty>No installed units on record.</Empty> : (
            <ul className="space-y-1 text-sm">
              {a.installed.by_model.map((m) => <li key={m.model} className="flex justify-between"><span className="text-white/80">{m.model}</span><span className="tabular-nums text-white">{m.units}</span></li>)}
            </ul>
          )}
          {a.specs.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {a.specs.map((s) => (
                <Link key={s.id} to={`/intel/comparison?ours=${s.counterpart || ""}&theirs=${s.model}`} className="rounded-full bg-white/5 px-2.5 py-1 text-xs text-jb-soft hover:bg-white/10">
                  Compare {s.model} with {s.counterpart || "ours"}
                </Link>
              ))}
            </div>
          )}
        </Card>
        <Card title="Recent changes">
          {!a.recent_changes.length ? <Empty>No changes in the last 6 months.</Empty> : (
            <ul className="space-y-2 text-sm">
              {a.recent_changes.map((e) => (
                <li key={e.id}><span className="text-white">{e.customer_name}</span> <span className="text-white/70">{e.kind.replace("_", " ")} {e.brand} {e.model} ({e.qty_before} to {e.qty_after})</span>
                  <span className="block text-xs text-white/45">{fmtDateTime(e.at)}{e.reason ? ` · ${e.reason}` : ""}</span></li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      <Card title="Accounts" className="mt-4">
        {!a.installed.items.length ? <Empty>No accounts on record.</Empty> : (
          <ul className="divide-y divide-white/[0.06] text-sm" aria-label="Accounts with their equipment">
            {a.installed.items.map((e) => (
              <li key={e.id} className="flex justify-between gap-2 py-2">
                <span>{e.customer_code ? <Link to={`/sales/customers/${e.customer_code}`} className="text-white hover:underline">{e.customer_name}</Link> : <span className="text-white">{e.customer_name} (prospect)</span>}
                  <span className="ml-2 text-xs text-white/45">{e.country}</span></span>
                <span className="tabular-nums text-white/80">{e.qty} x {e.brand} {e.model}</span>
              </li>
            ))}
          </ul>
        )}
        <Sources items={a.sources} />
      </Card>
      <CompetitorForm open={editing} onOpenChange={setEditing} initial={c} onDone={reload} />
    </>
  );
}
