/** A deal opens in a sheet: a side sheet on a computer, a bottom sheet on a phone. The first thing it offers is what
 *  the deal needs next (a quotation, or the quote it already has); the customer page is one quiet link away. */
import LostReason from "@/pages/sales/lostReason";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowUpRight, ChevronRight, FilePlus2, FileText, Paperclip, X } from "lucide-react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { toast } from "sonner";
import { API, api, errorText, getMediaToken } from "@/lib/api";
import { ScrollLock } from "@/lib/scrollLock";
import { fmtDate, fmtMoney, timeAgo } from "@/lib/format";
import { Status } from "@/components/biz";
import { Button, Input } from "@/components/ui";
import NativeSelect from "@/components/ui/NativeSelect";
import { isClosedStage } from "../deals";
import { useMedia } from "@/lib/useMedia";
import { useApi } from "@/lib/useApi";
import { connectRoute } from "@/components/bloom/connectPaths";

const useWide = () => useMedia("(min-width: 768px)");

const day = (v) => (v ? fmtDate(v) : null);

/** SALES-36: the expected close date reads like every other date in the app ("Dec 15, 2026"), not the browser's
 *  mm/dd/yyyy. The native date picker still does the picking: it sits invisibly over the field and opens on tap. */
function ClosePicker({ id, value, onPick, label = "Expected close" }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-[13px] text-white/55">{label}</label>
      <div className="relative">
        <div aria-hidden className={`flex min-h-11 items-center rounded-xl border border-white/10 bg-panel px-3 py-2.5 text-[14px] ${value ? "text-white" : "text-white/40"}`}>
          {value ? day(`${value}T00:00:00`) : "Pick a date"}
        </div>
        <input id={id} type="date" value={value} aria-label={`Expected close${value ? `, ${day(`${value}T00:00:00`)}` : ""}`}
          onClick={(e) => { try { e.currentTarget.showPicker?.(); } catch { /* older browsers open it themselves */ } }}
          onChange={(e) => onPick(e.target.value)}
          className="absolute inset-0 h-full w-full cursor-pointer opacity-0" />
      </div>
    </div>
  );
}

function DealRow({ k, children }) {
  if (children == null || children === "") return null;
  return (
    <div className="flex items-baseline justify-between gap-4 py-2.5">
      <dt className="text-[13px] text-white/55">{k}</dt>
      <dd className="min-w-0 text-right text-[14px] text-white">{children}</dd>
    </div>
  );
}

const STAGE_ORDER = ["lead", "rfq", "quoted", "lost"];
const fileHref = (f) => `${API}/activity/files/${f.post_id}/${f.id}?token=${encodeURIComponent(getMediaToken())}`;

/** P23 SOP step 5: one update for the deal: stage, next step date, remarks (kept on the feed; the reason when it is
 *  lost) and supporting files, saved together. */
function DealUpdate({ deal, stages, onSaved }) {
  const [stage, setStage] = useState(deal.stage);
  const [next, setNext] = useState((deal.next_step_at || "").slice(0, 10));
  const [remarks, setRemarks] = useState("");
  const [reason, setReason] = useState("");
  const [picked, setPicked] = useState([]);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);
  useEffect(() => { setStage(deal.stage); setNext((deal.next_step_at || "").slice(0, 10)); setRemarks(""); setPicked([]); }, [deal.id, deal.stage, deal.next_step_at]);
  const moved = stage !== deal.stage;
  const lost = moved && stage === "lost";
  const nextChanged = next !== (deal.next_step_at || "").slice(0, 10);
  const nothing = !moved && !nextChanged && !remarks.trim() && !picked.length;
  const save = async (e) => {
    e.preventDefault();
    if (lost && !reason) { toast.error("Pick why it was lost."); return; }
    setBusy(true);
    try {
      if (moved || nextChanged || (remarks.trim() && !picked.length)) {
        await api.patch(`/opportunities/${deal.id}`, {
          ...(moved ? { stage } : {}), ...(lost ? { lost_reason: reason } : {}), ...(nextChanged && next ? { next_step_at: next } : {}),
          ...(remarks.trim() && !lost ? { remarks: remarks.trim() } : {}),
        });
      }
      if (picked.length) {
        const fd = new FormData();
        if (remarks.trim() && !moved && !nextChanged) fd.append("text", remarks.trim());
        picked.forEach((f) => fd.append("files", f));
        await api.post(`/opportunities/${deal.id}/files`, fd);
      }
      toast.success(moved ? `Moved to ${stages[stage] || stage}` : "Deal updated");
      setRemarks(""); setPicked([]);
      onSaved();
    } catch (err) { toast.error(errorText(err)); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={save} className="mt-4 grid gap-3 rounded-[20px] bg-white/[0.04] p-4" aria-label="Update this deal">
      <h3 className="text-[15px] font-semibold">Update this deal</h3>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor={`deal-stage-${deal.id}`} className="mb-1.5 block text-[13px] text-white/55">Stage</label>
          <NativeSelect id={`deal-stage-${deal.id}`} aria-label="Stage" value={stage} onChange={(e) => setStage(e.target.value)}>
            {STAGE_ORDER.map((k) => <option key={k} value={k}>{stages[k] || k}</option>)}
          </NativeSelect>
        </div>
        <ClosePicker id={`deal-next-${deal.id}`} label="Next step" value={next} onPick={setNext} />
      </div>
      {lost ? <LostReason onChange={setReason} /> : (  /* FLOW3-1: the shared picker, not the remarks box */
        <div>
          <label htmlFor={`deal-remarks-${deal.id}`} className="mb-1.5 block text-[13px] text-white/55">Remarks</label>
          <textarea id={`deal-remarks-${deal.id}`} rows={2} value={remarks} maxLength={2000} onChange={(e) => setRemarks(e.target.value)}
            placeholder="What happened: a call, a visit, the customer's answer"
            className="w-full resize-y rounded-xl border border-white/10 bg-panel px-3 py-2 text-[14px] text-white outline-none focus:border-jb" data-testid="deal-remarks" />
        </div>
      )}
      {picked.length > 0 && <p className="text-[13px] text-white/65">{picked.map((f) => f.name).join(", ")}</p>}
      <div className="flex items-center gap-2">
        <Button type="button" variant="ghost" onClick={() => fileRef.current?.click()}><Paperclip size={14} aria-hidden /> Attach</Button>
        <input ref={fileRef} type="file" multiple hidden accept="image/*,application/pdf" onChange={(e) => { setPicked([...e.target.files].slice(0, 6)); e.target.value = ""; }} />
        <Button type="submit" busy={busy} disabled={nothing} className="ml-auto" data-testid="deal-save-update">Save update</Button>
      </div>
    </form>
  );
}

/** P26A: "Open in Connect" lands on the customer's chat when it is linked, else on the Chats list. */
function ConnectLink({ dealId, onClose }) {
  const { data } = useApi(`/connect/opportunities/${dealId}/link`);
  if (!data) return null;
  return (
    <Link to={data.connect_contact_id ? connectRoute("chats", data.connect_contact_id) : connectRoute("chats")} onClick={onClose}
          className="inline-flex items-center gap-1 text-white/60 hover:text-white" data-testid="deal-open-in-connect">
      Open in Connect <ArrowUpRight size={13} />
    </Link>
  );
}

export default function DealSheet({ deal, stageLabel, canCreate, canIntel, canEdit, stages = {}, onStage, onChanged, onClose }) {
  const nav = useNavigate();
  const wide = useWide();
  const [full, setFull] = useState(null);
  const [posts, setPosts] = useState(null);
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const id = deal?.id;
  const customer = deal?.customer_code;

  const [tick, setTick] = useState(0);
  const reloadSheet = () => setTick((n) => n + 1);
  useEffect(() => {
    if (!tick) { setFull(null); setPosts(null); }
    if (!id) return undefined;
    let live = true;
    api.get(`/opportunities/${id}`).then((r) => live && setFull(r.data)).catch(() => live && setFull({ quotations: [] }));
    api.get("/activity/feed", { params: { customer, limit: 50 } })
      .then((r) => live && setPosts((r.data.items || []).filter((p) => (p.refs || []).some((x) => x.id === id)).slice(0, 6)))
      .catch(() => live && setPosts([]));
    return () => { live = false; };
  }, [id, customer, tick]);

  useEffect(() => { setNote(""); }, [id]);
  const addNote = async (e) => {
    e.preventDefault();
    if (!note.trim() || saving) return;
    setSaving(true);
    try {
      const r = await api.post(`/opportunities/${id}/notes`, { text: note.trim() });
      setPosts((xs) => [{ id: r.data.post.id, title: r.data.post.body, actor: r.data.post.actor, at: r.data.post.at }, ...(xs || [])]);
      setNote("");
      toast.success("Note added");
    } catch (err) { toast.error(errorText(err)); } finally { setSaving(false); }
  };
  const setClose = async (v) => {
    if (!v || v === (deal.expected_close || "").slice(0, 10)) return;
    try { await api.patch(`/opportunities/${id}`, { expected_close: v }); toast.success("Close date saved"); onChanged?.(); }
    catch (err) { toast.error(errorText(err)); }
  };

  const quotes = full ? full.quotations || [] : null;
  const latest = quotes?.[0];
  const closed = isClosedStage(deal?.stage);
  const go = (to) => { onClose(); nav(to); };
  const items = deal?.rfq?.items || [];

  const side = wide
    ? "inset-y-0 right-0 h-full w-[440px] max-w-[92vw] data-[state=open]:slide-in-from-right data-[state=closed]:slide-out-to-right"
    : "inset-x-0 bottom-0 max-h-[88dvh] rounded-t-[28px] data-[state=open]:slide-in-from-bottom data-[state=closed]:slide-out-to-bottom";

  return (
    <DialogPrimitive.Root open={!!deal} onOpenChange={(o) => !o && onClose()}>
      <DialogPrimitive.Portal>
        <ScrollLock />
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <DialogPrimitive.Content aria-describedby={undefined}
          className={`fixed z-50 flex flex-col bg-ink-800 text-white shadow-2xl outline-none duration-300 data-[state=open]:animate-in data-[state=closed]:animate-out ${side}`}>
          {deal && (
            <>
              {!wide && <div aria-hidden className="mx-auto mt-2.5 h-1 w-9 rounded-full bg-white/20" />}
              <header className="flex items-start gap-3 px-6 pb-3 pt-5">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-[13px] text-white/55">{deal.customer_name}</p>
                  <DialogPrimitive.Title className="mt-0.5 text-[20px] font-semibold leading-tight tracking-tight">{deal.title}</DialogPrimitive.Title>
                  <p className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-white/60">
                    <span className="rounded-full bg-jb/15 px-2 py-0.5 text-[12px] font-semibold text-jb-soft">{stageLabel}</span>
                    {deal.stale && <span className="text-amber-300">Quiet for a while</span>}
                    {deal.number && <span>{deal.number}</span>}
                  </p>
                </div>
                <DialogPrimitive.Close aria-label="Close" className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-white/[0.08] text-white/70 outline-none hover:text-white focus-visible:ring-2 focus-visible:ring-jb">
                  <X size={16} />
                </DialogPrimitive.Close>
              </header>

              <div className="min-h-0 flex-1 overflow-y-auto px-6 pb-6">
                <p className="text-[32px] font-semibold leading-none tracking-tight tabular-nums">
                  {deal.value_minor ? fmtMoney(deal.value_minor, deal.currency) : <span className="text-[20px] font-medium text-white/40">No value yet</span>}
                </p>

                <section aria-label="Quotation" className="mt-5 rounded-[20px] bg-white/[0.06] p-4">
                  {quotes === null ? <div className="h-16 animate-pulse rounded-xl bg-white/[0.06]" aria-busy="true" />
                    : latest ? (
                      <>
                        <div className="flex items-center gap-2">
                          <p className="text-[15px] font-semibold">{latest.number}</p>
                          <Status value={latest.status} />
                          <p className="ml-auto text-[15px] font-semibold tabular-nums">{fmtMoney(latest.total_minor, latest.currency || deal.currency)}</p>
                        </div>
                        <p className="mt-1 text-[13px] text-white/55">{quotes.length > 1 ? `Latest of ${quotes.length} quotations for this deal.` : "The quotation for this deal."}</p>
                        <Button className="mt-3 w-full" onClick={() => go(`/sales/quotations/${latest.id}`)}>Open quote <ChevronRight size={15} /></Button>
                      </>
                    ) : closed ? <p className="text-[14px] text-white/60">This deal is {deal.stage === "won" ? "won" : "closed"} and has no quotation on file.</p> : (
                      <>
                        <p className="text-[15px] font-semibold">No quotation yet</p>
                        <p className="mt-1 text-[13px] text-white/55">
                          {canCreate
                            ? `We'll start it for ${deal.customer_name}${items.length ? ` with the ${items.length} item${items.length === 1 ? "" : "s"} they asked for` : ""}. You review it before anything is sent.`
                            : "Ask someone with sales access to prepare one."}
                        </p>
                        {canCreate && (
                          <Button className="mt-3 w-full" autoFocus onClick={() => go(`/sales/quotations/new?customer=${deal.customer_code}&opportunity=${deal.id}`)}>
                            <FilePlus2 size={15} /> Create quotation
                          </Button>
                        )}
                      </>
                    )}
                </section>

                {canEdit && deal.stage !== "won" && onStage && (
                  <>
                    <DealUpdate deal={{ ...deal, next_step_at: full?.next_step_at ?? deal.next_step_at }} stages={stages} onSaved={() => { onChanged?.(); reloadSheet(); }} />
                    <div className="mt-4"><ClosePicker id={`deal-close-${id}`} value={(deal.expected_close || "").slice(0, 10)} onPick={setClose} /></div>
                  </>
                )}

                <dl className="mt-4 divide-y divide-white/[0.07]">
                  <DealRow k="Owner">{deal.owner?.name}</DealRow>
                  {!(canEdit && deal.stage !== "won" && onStage) && <DealRow k="Expected close">{day(deal.expected_close)}</DealRow>}
                  <DealRow k="Moved to this stage">{deal.stage_changed_at ? timeAgo(deal.stage_changed_at) : null}</DealRow>
                  <DealRow k="Added">{day(deal.created_at)}</DealRow>
                  <DealRow k="Next step">{day(full?.next_step_at || deal.next_step_at)}</DealRow>
                  <DealRow k="Customer RFQ">{deal.rfq?.reference}</DealRow>
                  {deal.stage === "lost" && <DealRow k="Why it was lost">{deal.lost_reason || "Not recorded"}</DealRow>}
                </dl>

                {items.length > 0 && (
                  <section className="mt-4">
                    <h3 className="text-[13px] font-medium text-white/55">Items they asked for</h3>
                    <ul className="mt-1.5 space-y-1 text-[14px]">
                      {items.map((it, i) => <li key={i} className="flex justify-between gap-4"><span className="truncate">{it.sku}</span><span className="tabular-nums text-white/60">x {it.qty}</span></li>)}
                    </ul>
                  </section>
                )}

                {(full?.files || []).length > 0 && (
                  <section className="mt-4" aria-label="Files">
                    <h3 className="text-[13px] font-medium text-white/55">Files</h3>
                    <ul className="mt-1.5 flex flex-wrap gap-2">
                      {full.files.map((f) => (
                        <li key={f.id}>
                          <a href={fileHref(f)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-full bg-white/[0.06] px-3 py-1.5 text-[13px] text-white/85 hover:bg-white/[0.1]">
                            <FileText size={13} aria-hidden /> <span className="max-w-[12rem] truncate">{f.name}</span>
                          </a>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}

                <section className="mt-5">
                  <h3 className="text-[13px] font-medium text-white/55">Activity</h3>
                  {canEdit && (
                    <form onSubmit={addNote} className="mt-2 flex gap-2">
                      <Input aria-label="Add a note" placeholder="Add a note or log a call" value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
                      <Button type="submit" busy={saving} disabled={!note.trim()}>Add</Button>
                    </form>
                  )}
                  {posts === null ? <div className="mt-2 h-10 animate-pulse rounded-xl bg-white/[0.05]" aria-busy="true" />
                    : posts.length ? (
                      <ol className="mt-2 space-y-2.5">
                        {posts.map((p) => (
                          <li key={p.id} className="text-[14px] leading-snug">
                            <p>{p.title}</p>
                            <p className="text-[12px] text-white/45">{p.actor?.name ? `${p.actor.name}, ` : ""}{timeAgo(p.at || p.created_at)}</p>
                          </li>
                        ))}
                      </ol>
                    ) : <p className="mt-2 text-[14px] text-white/45">Nothing logged on this deal yet.</p>}
                </section>

                <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-2 text-[14px]">
                  <Link to={`/sales/customers/${deal.customer_code}`} onClick={onClose} className="text-jb-soft underline-offset-2 hover:underline">View {deal.customer_name}</Link>
                  <ConnectLink dealId={deal.id} onClose={onClose} />
                  {canIntel && (
                    <Link to={`/intel/deals?opp=${deal.id}`} onClick={onClose} className="inline-flex items-center gap-1 text-white/60 hover:text-white">Deal analysis <ArrowUpRight size={13} /></Link>
                  )}
                </div>
              </div>
            </>
          )}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
