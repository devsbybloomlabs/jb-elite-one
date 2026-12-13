import { useEffect, useRef, useState } from "react";
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";
import RubberSegment from "@/components/ui/motion/RubberSegment";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowUpRight, Check, ChevronDown, X } from "lucide-react";
import { toast } from "sonner";
import { api, errorText, photoUrl } from "@/lib/api";
import { fmtDateTime, timeAgo } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Button, PageHeader } from "@/components/ui";
import { TextArea } from "@/components/biz";

const TABS = [{ key: "open", label: "Waiting" }, { key: "approved", label: "Approved" }, { key: "rejected", label: "Rejected" }];
const EMPTY = { open: "Nothing here is yours to review. Reviews for other people's work go to them, not to this list.", approved: "Nothing approved yet.", rejected: "Nothing rejected yet." };

/** True when the AI attached nothing to look at: approving it would be approving blind (PLAT-27). */
const emptyProposal = (p) => !p || (p.kind === "fields" && !p.rows?.length) || (p.kind === "list" && !p.items?.length)
  || (p.kind === "text" && !p.text) || (!["fields", "list", "text", "photos", "json"].includes(p.kind) && !p.label);

function Block({ title, children, className = "" }) {
  return (
    <section className={`py-4 ${className}`}>
      <h3 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-white/45">{title}</h3>
      {children}
    </section>
  );
}

function Proposal({ p }) {
  if (p.kind === "text") {
    return (
      <>
        {p.label && <p className="mb-1.5 text-[13px] text-white/55">{p.label}</p>}
        <p className="whitespace-pre-wrap rounded-2xl bg-white/[0.06] p-4 text-[14px] leading-relaxed text-white">{p.text || "(empty)"}</p>
        {p.note && <p className="mt-2 text-[13px] text-white/55">{p.note}</p>}
      </>
    );
  }
  if (p.kind === "fields") {
    return (
      <>
        {p.label && <p className="mb-1.5 text-[13px] text-white/55">{p.label}</p>}
        {p.rows?.length ? (
          <dl className="divide-y divide-white/[0.07] rounded-2xl bg-white/[0.06] px-4">
            {p.rows.map((r, i) => (
              <div key={i} className="flex items-baseline justify-between gap-4 py-2.5">
                <dt className="text-[13px] text-white/60">{r.label}</dt>
                <dd className="min-w-0 break-words text-right text-[14px] text-white">{r.value}</dd>
              </div>
            ))}
          </dl>
        ) : <p className="text-[14px] text-white/50">No details were attached.</p>}
        {p.note && <p className="mt-2 text-[13px] text-white/55">{p.note}</p>}
      </>
    );
  }
  if (p.kind === "photos") {
    return (
      <>
        {p.label && <p className="mb-1.5 text-[13px] text-white/55">{p.label}</p>}
        <div className="grid grid-cols-2 gap-3">
          {(p.images || []).map((im) => (
            <figure key={im.path}>
              <img src={photoUrl(im.path)} alt={im.label} className="aspect-[4/3] w-full rounded-2xl bg-white/[0.06] object-cover" />
              <figcaption className="mt-1.5 text-[13px] text-white/60">{im.label}</figcaption>
            </figure>
          ))}
        </div>
        {p.rows?.length > 0 && (
          <dl className="mt-3 divide-y divide-white/[0.07] rounded-2xl bg-white/[0.06] px-4">
            {p.rows.map((r, i) => (
              <div key={i} className="flex items-baseline justify-between gap-4 py-2.5">
                <dt className="text-[13px] text-white/60">{r.label}</dt>
                <dd className="min-w-0 break-words text-right text-[14px] text-white">{r.value}</dd>
              </div>
            ))}
          </dl>
        )}
      </>
    );
  }
  if (p.kind === "list") {
    return (
      <>
        {p.label && <p className="mb-1.5 text-[13px] text-white/55">{p.label}</p>}
        {p.items?.length ? (
          <ul className="list-disc space-y-1 rounded-2xl bg-white/[0.06] py-3 pl-8 pr-4 text-[14px]">{p.items.map((x, i) => <li key={i}>{x}</li>)}</ul>
        ) : <p className="text-[14px] text-white/50">No details were attached.</p>}
        {p.note && <p className="mt-2 text-[13px] text-white/55">{p.note}</p>}
      </>
    );
  }
  if (p.kind === "json") {
    return (
      <>
        {p.label && <p className="mb-1.5 text-[13px] text-white/55">{p.label}</p>}
        <pre className="max-h-56 overflow-auto rounded-2xl bg-white/[0.06] p-4 text-[12px] leading-5 text-white/75">{JSON.stringify(p.data, null, 2)}</pre>
      </>
    );
  }
  return <p className="text-[14px] text-white/50">{p.label || "No details were attached."}</p>;
}

function Confidence({ v }) {
  if (v.confidence == null) return <p className="text-[13px] text-white/55">The AI gave no confidence score.</p>;
  const pct = Math.round(v.confidence * 100);
  const thr = v.threshold ? Math.round(v.threshold * 100) : null;
  return (
    <div className="mt-3">
      <div className="mb-1.5 flex items-baseline justify-between text-[13px]">
        <span className="text-white/60">AI confidence</span>
        <span className="font-semibold tabular-nums">{pct}%{thr != null && <span className="font-normal text-white/45"> (acts alone at {thr}%)</span>}</span>
      </div>
      <div className="relative h-1.5 rounded-full bg-white/10" role="img" aria-label={`Confidence ${pct} percent`}>
        <div className={`h-full rounded-full ${thr != null && pct < thr ? "bg-amber-400" : "bg-jb"}`} style={{ width: `${pct}%` }} />
        {thr != null && <span aria-hidden className="absolute -top-0.5 h-2.5 w-0.5 rounded bg-white/70" style={{ left: `${thr}%` }} />}
      </div>
    </div>
  );
}

function Detail({ r, onDone }) {
  const v = r.view;
  const open = r.status === "open";
  const ed = v.editable;
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(() => (ed?.field === "json" ? JSON.stringify(r.proposed, null, 2) : (r.proposed || {})[ed?.field] || ""));
  const [rejecting, setRejecting] = useState(false);
  const [why, setWhy] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const check = v.framing === "check"; // a person's check (e.g. something done offline), not an AI proposal
  const blind = emptyProposal(v.proposal) && !v.changes?.length && !(editing && ed);

  const resolve = async (approve) => {
    setErr("");
    let edited;
    if (approve && editing && ed) {
      if (ed.field === "json") {
        try { edited = JSON.parse(text); } catch { setErr("The edited items aren't in a valid format. Cancel the edit to keep what the AI proposed."); return; }
      } else edited = { ...(r.proposed || {}), [ed.field]: text };
    }
    if (!approve && why.trim().length < 3) { setErr("Say briefly why you are rejecting it."); return; }
    setBusy(true);
    try {
      const res = await api.post(`/ai/reviews/${r.id}/resolve`, { approve, edited, comment: approve ? undefined : why.trim() });
      const out = res.data.result;
      if (out?.outcome && out.outcome !== "done" && out.reason) toast.message(`Approved, but: ${out.reason}`);
      else toast.success(approve ? "Approved" : "Rejected");
      onDone();
    } catch (e) { setErr(errorText(e)); } finally { setBusy(false); }
  };

  const keys = (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && open && !busy && (rejecting || !blind)) { e.preventDefault(); resolve(!rejecting); }
    else if (e.key === "Escape" && rejecting) { e.stopPropagation(); setRejecting(false); setErr(""); }
  };

  return (
    <div onKeyDown={keys} className="divide-y divide-white/[0.07] px-5 pb-5 md:px-6">
      <Block title={check ? "What needs a look" : "What the AI wants to do"}>
        <p className="text-[15px] font-medium leading-snug">{v.title}</p>
        {v.quote?.text && (
          <figure className="mt-3">
            <figcaption className="mb-1 text-[13px] text-white/55">{v.quote.label}</figcaption>
            <blockquote className="whitespace-pre-wrap rounded-2xl border-l-2 border-white/20 bg-white/[0.03] px-4 py-3 text-[14px] leading-relaxed text-white/75">{v.quote.text}</blockquote>
          </figure>
        )}
      </Block>

      <Block title={check ? "Details" : "The AI's proposal"}>
        {editing && ed ? (
          <TextArea label={ed.label} rows={ed.field === "json" ? 10 : 8} value={text} onChange={(e) => setText(e.target.value)} />
        ) : <Proposal p={v.proposal} />}
        {v.changes?.length > 0 && (
          <table className="mt-3 w-full text-left text-[14px]">
            <caption className="sr-only">Changes</caption>
            <thead><tr className="text-[12px] text-white/45"><th className="pb-1 font-medium">What changes</th><th className="pb-1 font-medium">Now</th><th className="pb-1 font-medium">After you approve</th></tr></thead>
            <tbody>
              {v.changes.map((c, i) => (
                <tr key={i} className="border-t border-white/[0.07]">
                  <td className="py-2 pr-3 text-white/60">{c.label}</td>
                  <td className="py-2 pr-3 text-white/60 line-through decoration-white/30">{c.before}</td>
                  <td className="py-2 font-medium">{c.after}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {open && ed && (
          <button type="button" onClick={() => setEditing(!editing)} className="mt-2 text-[13px] text-jb-soft hover:underline">
            {editing ? "Keep the AI's version" : ed.field === "json" ? "Edit before approving" : `${ed.label} before approving`}
          </button>
        )}
      </Block>

      <Block title={check ? "Why it is here" : "Why a person is asked"}>
        <p className="text-[14px] leading-snug">{v.rule.text}</p>
        {v.rule.detail && <p className="mt-1 text-[13px] text-white/55">{v.rule.detail}</p>}
        {v.reasons?.length > 0 && <ul className="mt-2 list-disc space-y-0.5 pl-5 text-[14px] text-white/75">{v.reasons.map((x, i) => <li key={i}>{x}</li>)}</ul>}
        {!check && <Confidence v={v} />}
      </Block>

      {v.sources?.length > 0 && (
        <Block title={check ? "Record" : "Based on"}>
          <ul className="space-y-1.5">
            {v.sources.map((s, i) => (
              <li key={`${s.type}-${s.id}-${i}`}>
                {s.link ? (
                  <Link to={s.link} className="group flex items-center gap-3 rounded-2xl bg-white/[0.06] px-4 py-2.5 hover:bg-white/[0.1] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb">
                    <span className="min-w-0 flex-1"><span className="block text-[12px] text-white/50">{s.kind}</span><span className="block truncate text-[14px]">{s.label}</span>{s.detail && <span className="block truncate text-[12px] text-white/45">{s.detail}</span>}</span>
                    <ArrowUpRight size={15} className="shrink-0 text-white/40 group-hover:text-white" aria-hidden />
                  </Link>
                ) : (
                  <div className="rounded-2xl bg-white/[0.06] px-4 py-2.5"><span className="block text-[12px] text-white/50">{s.kind}</span><span className="block truncate text-[14px]">{s.label}</span></div>
                )}
              </li>
            ))}
          </ul>
        </Block>
      )}

      <Block title={open ? "What happens next" : "What happened"}>
        {open ? (
          <dl className="space-y-2 text-[14px]">
            <div><dt className="inline font-semibold">If you approve: </dt><dd className="inline text-white/75">{v.on_approve}</dd></div>
            <div><dt className="inline font-semibold">If you reject: </dt><dd className="inline text-white/75">{v.on_reject}</dd></div>
          </dl>
        ) : (
          <p className="text-[14px] text-white/75">
            {r.status === "approved" ? "Approved" : r.status === "rejected" ? "Rejected" : "Closed"} by {r.resolved_name || "a colleague"} {r.resolved_at ? `on ${fmtDateTime(r.resolved_at)}` : ""}.
            {r.comment ? ` Reason: ${r.comment}` : ""}
          </p>
        )}
        <p className="mt-2 text-[13px] text-white/45">
          Sent to {r.assigned_name || r.route_role_label || "the team"} {fmtDateTime(r.created_at)}.
        </p>
      </Block>

      {open && (
        <div className="pt-4">
          <Alert>{err}</Alert>
          {rejecting ? (
            <div className="space-y-2">
              <TextArea label="Why are you rejecting it?" rows={2} autoFocus value={why} onChange={(e) => setWhy(e.target.value)} placeholder="This is saved with the decision" />
              <div className="flex flex-wrap gap-2">
                <Button variant="danger" busy={busy} onClick={() => resolve(false)}><X size={15} /> Reject</Button>
                <Button variant="ghost" disabled={busy} onClick={() => { setRejecting(false); setErr(""); }}>Back</Button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              {blind && <p className="basis-full pb-1 text-[13px] text-amber-300">There is nothing to approve: no amount, payee or record came with this request. Reject it and say what is missing.</p>}
              <Button busy={busy} disabled={blind} onClick={() => resolve(true)}><Check size={15} /> {editing ? "Approve with my edit" : "Approve"}</Button>
              <Button variant="ghost" disabled={busy} onClick={() => { setRejecting(true); setErr(""); }}>Reject</Button>
              <span className="ml-auto hidden text-[12px] text-white/35 md:inline">Cmd+Enter to confirm</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function ReviewRow({ r, expanded, onToggle, rowRef, onArrow }) {
  const v = r.view;
  return (
    <li className={`overflow-hidden rounded-[20px] transition-colors ${expanded ? "bg-ink-800" : "bg-white/[0.04] hover:bg-white/[0.07]"}`}>
      <h2>
        <button ref={rowRef} type="button" aria-expanded={expanded} aria-controls={`rv-${r.id}`} onClick={onToggle}
          onKeyDown={(e) => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); onArrow(e.key === "ArrowDown" ? 1 : -1); } }}
          className="flex w-full items-start gap-3 px-5 py-4 text-left outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-jb md:px-6">
          <span className="min-w-0 flex-1">
            {v.label !== v.title && <span className="block text-[12px] font-medium text-white/50">{v.label}</span>}
            <span className="mt-0.5 block text-[15px] font-medium leading-snug">{v.title}</span>
            <span className="mt-1 block text-[13px] leading-snug text-white/55">{v.rule.kind === "confidence" || v.rule.kind === "flagged" ? v.rule.text : v.rule.text.split(". ")[0].replace(/\.$/, "")}</span>
          </span>
          <span className="flex shrink-0 items-center gap-2 pt-0.5 text-[12px] text-white/45">
            <span className="hidden sm:inline">{timeAgo(r.created_at)}</span>
            <ChevronDown size={16} aria-hidden className={`transition-transform duration-200 ${expanded ? "rotate-180" : ""}`} />
          </span>
        </button>
      </h2>
      {expanded && <div id={`rv-${r.id}`} role="region" aria-label={v.title}><Detail r={r} onDone={onToggle.done} /></div>}
    </li>
  );
}

/** AI-09: actions the AI could not take alone, waiting for a named person. */
export default function AiReviews() {
  const { id } = useParams();
  const nav = useNavigate();
  const [status, setStatus] = useState("open");
  const [mine, setMine] = useState(true);
  const picked = useRef(false);   // true once the person chose a scope themselves
  const [sp] = useSearchParams();
  const [kind, setKind] = useState(() => sp.get("kind") || null); // e.g. offline_review, from People Hub > Attendance
  const { data, error, reload } = useApi("/ai/reviews", { status, mine, action: kind || undefined });
  const [openId, setOpenId] = useState(id || null);
  const refs = useRef({});
  const items = data?.items || [];

  // a link from a notification (/ai/reviews/air-...) opens that item, whatever list it is in
  useEffect(() => {
    if (!id) return;
    setOpenId(id);
    api.get(`/ai/reviews/${id}`).then((r) => { if (r.data.status !== status) setStatus(r.data.status); }).catch(() => {});
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  // nothing assigned to me: show everything open for my roles instead of an empty page, and say so
  // (only for people who may see the team's queue: a view-only role never sees other people's items, PLAT-28)
  const team = data?.team !== false;
  useEffect(() => {
    if (data && team && mine && !picked.current && status === "open" && !id && data.items.length === 0) setMine(false);
  }, [data, team, mine, status, id]);
  useEffect(() => {
    if (id && data && refs.current[id]) refs.current[id].scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [id, data]);

  const toggle = (rid) => { const next = openId === rid ? null : rid; setOpenId(next); if (id) nav("/ai/reviews", { replace: true }); };
  const done = (rid) => {
    const i = items.findIndex((x) => x.id === rid);
    const next = items[i + 1]?.id || items[i - 1]?.id || null;
    setOpenId(next && status === "open" ? next : null);
    reload();
    if (next && status === "open") setTimeout(() => refs.current[next]?.focus({ preventScroll: true }), 60);
  };
  const arrow = (from, d) => { const j = items.findIndex((x) => x.id === from) + d; if (items[j]) refs.current[items[j].id]?.focus(); };

  return (
    <>
      {kind === "offline_review" ? (
        <PageHeader title="Done offline: needs a look" sub="Things done on a phone without a connection that arrived late, no longer fit what was on record, or change pay. Open one to see what happened, then approve to mark it checked."
          actions={<Button variant="ghost" onClick={() => { setKind(null); setOpenId(null); nav("/ai/reviews", { replace: true }); }}>Show the whole queue</Button>} />
      ) : (
        <PageHeader title="AI review queue" sub="Things the AI will not do on its own. Open one to see exactly what it wants to do and why, then approve or reject." />
      )}
      <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2">
      <TabRow as="div" plain role="tablist" aria-label="Show">
        {TABS.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={status === t.key} onClick={() => { setStatus(t.key); setOpenId(null); if (id) nav("/ai/reviews", { replace: true }); }}
            className={tabClass(status === t.key)}>{t.label}</button>
        ))}
      </TabRow>
      {/* P21 H2: a Rubber Segment of pressed buttons */}
      {team && <RubberSegment pressed fit size="sm" aria-label="Whose reviews" value={mine ? "mine" : "all"}
        items={[{ value: "mine", label: "Assigned to me" }, { value: "all", label: "Everyone's" }]}
        onChange={(v) => { picked.current = true; setMine(v === "mine"); setOpenId(null); }} />}
      </div>
      <Alert>{error}</Alert>
      {!data && !error && <div className="h-24 animate-pulse rounded-[20px] bg-white/[0.04]" aria-busy="true" />}
      {data && items.length === 0 && <p className="rounded-[20px] bg-white/[0.04] px-4 py-14 text-center text-[14px] text-white/45">{mine || !team ? EMPTY[status] : `Nothing ${status === "open" ? "is waiting" : status} for ${data.all ? "anyone" : "your team"}.`}{mine && team && status === "open" && " Switch to Everyone's to see what your team has queued."}</p>}
      <ul className="space-y-2.5">
        {items.map((r) => (
          <ReviewRow key={r.id} r={r} expanded={openId === r.id} rowRef={(el) => { refs.current[r.id] = el; }} onArrow={(d) => arrow(r.id, d)}
            onToggle={Object.assign(() => toggle(r.id), { done: () => done(r.id) })} />
        ))}
      </ul>
    </>
  );
}
