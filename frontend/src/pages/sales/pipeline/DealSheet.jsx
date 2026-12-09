/** A deal opens in a sheet: a side sheet on a computer, a bottom sheet on a phone. The first thing it offers is what
 *  the deal needs next (a quotation, or the quote it already has); the customer page is one quiet link away. */
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowUpRight, ChevronRight, FilePlus2, X } from "lucide-react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { api } from "@/lib/api";
import { ScrollLock } from "@/lib/scrollLock";
import { fmtMoney, timeAgo } from "@/lib/format";
import { Status } from "@/components/biz";
import { Button } from "@/components/ui";

function useWide() {
  const q = "(min-width: 768px)";
  const [wide, setWide] = useState(() => typeof window !== "undefined" && !!window.matchMedia?.(q).matches);
  useEffect(() => {
    const m = window.matchMedia(q);
    const on = () => setWide(m.matches);
    m.addEventListener?.("change", on);
    return () => m.removeEventListener?.("change", on);
  }, []);
  return wide;
}

const day = (v) => (v ? new Date(v).toLocaleDateString("en-PH", { month: "short", day: "numeric", year: "numeric" }) : null);

function Row({ k, children }) {
  if (children == null || children === "") return null;
  return (
    <div className="flex items-baseline justify-between gap-4 py-2.5">
      <dt className="text-[13px] text-white/55">{k}</dt>
      <dd className="min-w-0 text-right text-[14px] text-white">{children}</dd>
    </div>
  );
}

export default function DealSheet({ deal, stageLabel, canCreate, canIntel, onClose }) {
  const nav = useNavigate();
  const wide = useWide();
  const [full, setFull] = useState(null);
  const [posts, setPosts] = useState(null);
  const id = deal?.id;
  const customer = deal?.customer_code;

  useEffect(() => {
    setFull(null); setPosts(null);
    if (!id) return undefined;
    let live = true;
    api.get(`/opportunities/${id}`).then((r) => live && setFull(r.data)).catch(() => live && setFull({ quotations: [] }));
    api.get("/activity/feed", { params: { customer, limit: 50 } })
      .then((r) => live && setPosts((r.data.items || []).filter((p) => (p.refs || []).some((x) => x.id === id)).slice(0, 6)))
      .catch(() => live && setPosts([]));
    return () => { live = false; };
  }, [id, customer]);

  const quotes = full ? full.quotations || [] : null;
  const latest = quotes?.[0];
  const closed = deal?.stage === "won" || deal?.stage === "lost";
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

                <dl className="mt-4 divide-y divide-white/[0.07]">
                  <Row k="Owner">{deal.owner?.name}</Row>
                  <Row k="Expected close">{day(deal.expected_close)}</Row>
                  <Row k="Moved to this stage">{deal.stage_changed_at ? timeAgo(deal.stage_changed_at) : null}</Row>
                  <Row k="Added">{day(deal.created_at)}</Row>
                  <Row k="Customer RFQ">{deal.rfq?.reference}</Row>
                  {deal.stage === "lost" && <Row k="Why it was lost">{deal.lost_reason}</Row>}
                </dl>

                {items.length > 0 && (
                  <section className="mt-4">
                    <h3 className="text-[13px] font-medium text-white/55">Items they asked for</h3>
                    <ul className="mt-1.5 space-y-1 text-[14px]">
                      {items.map((it, i) => <li key={i} className="flex justify-between gap-4"><span className="truncate">{it.sku}</span><span className="tabular-nums text-white/60">x {it.qty}</span></li>)}
                    </ul>
                  </section>
                )}

                <section className="mt-5">
                  <h3 className="text-[13px] font-medium text-white/55">Activity</h3>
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
