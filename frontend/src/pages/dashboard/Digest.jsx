import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Badge, Input } from "@/components/ui";

/** CEO-06: every visit report and engineer after-work report for one day, built from the records. */
export default function Digest() {
  const [params] = useSearchParams();
  const linked = params.get("digest");
  const [day, setDay] = useState(linked || "");
  const { data: d, error } = useApi("/dashboard/digest", day ? { date: day } : {});
  const { can } = useAuth();
  const ref = useRef(null);
  useEffect(() => { if (linked && ref.current) ref.current.scrollIntoView({ block: "start" }); }, [linked]);
  return (
    <section ref={ref} className="card p-5" aria-label="Daily digest">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="card-title">Daily digest</h2>
          <p className="card-sub">Visit minutes and engineer reports, collected automatically{d?.stored ? " · sent to the CEO" : ""}</p>
        </div>
        <Input label="Day" type="date" value={day || d?.date || ""} onChange={(e) => setDay(e.target.value)} className="w-44" />
      </div>
      {error && <p role="alert" className="mt-3 text-sm text-rose-300">{error}</p>}
      {d && (
        <>
          <ul className="mt-3 space-y-1 text-sm text-white/80">
            {d.highlights.map((h) => <li key={h} className="flex gap-2"><span aria-hidden className="text-jb">•</span><span>{h}</span></li>)}
          </ul>
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <div>
              <h3 className="text-sm font-semibold">Visit reports ({d.visits.length})</h3>
              <ul className="mt-1 divide-y divide-white/[0.05] text-sm">
                {d.visits.slice(0, 12).map((v) => {
                  const row = (
                    <>
                      <span className="shrink-0 font-mono text-xs text-white/50">{v.number}</span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate">{v.customer_name} <span className="text-white/45">· {v.rep}</span></span>
                        <span className="block truncate text-xs text-white/50">{v.summary}</span>
                      </span>
                      <Badge tone={v.status === "confirmed" ? "green" : "neutral"}>{v.status}</Badge>
                    </>
                  );
                  return <li key={v.id}>{can("field") ? <Link to={v.link} className="flex items-center gap-2 py-2 hover:text-white">{row}</Link> : <div className="flex items-center gap-2 py-2">{row}</div>}</li>;
                })}
                {!d.visits.length && <li className="py-3 text-white/40">No visit reports this day.</li>}
              </ul>
            </div>
            <div>
              <h3 className="text-sm font-semibold">Engineer reports ({d.service.length})</h3>
              <ul className="mt-1 divide-y divide-white/[0.05] text-sm">
                {d.service.slice(0, 12).map((r) => {
                  const row = (
                    <>
                      <span className="shrink-0 font-mono text-xs text-white/50">{r.number}</span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate">{r.customer_name} <span className="text-white/45">· {r.engineer}</span></span>
                        <span className="block truncate text-xs text-white/50">{r.summary}</span>
                      </span>
                      <Badge tone={r.fixed ? "green" : "amber"}>{r.fixed ? "fixed" : "follow up"}</Badge>
                    </>
                  );
                  return <li key={r.id}>{can("service") ? <Link to={r.link} className="flex items-center gap-2 py-2 hover:text-white">{row}</Link> : <div className="flex items-center gap-2 py-2">{row}</div>}</li>;
                })}
                {!d.service.length && <li className="py-3 text-white/40">No engineer reports this day.</li>}
              </ul>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
