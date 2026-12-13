/** The pipeline board: five stage columns that scroll on their own, cards you lift and drop with the mouse, a finger
 *  (press and hold) or the keyboard (Space, arrows, Space). The slot a card will land in is worked out from where the
 *  lifted card is on screen, so it works the same for all three inputs and while the board or a column scrolls. */
import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DndContext, DragOverlay, KeyboardSensor, MouseSensor, TouchSensor, useDraggable, useSensor, useSensors } from "@dnd-kit/core";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowUpRight, FilePlus2, GripVertical, MoreHorizontal, Plus } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { fmtCompact, fmtMoney, timeAgo } from "@/lib/format";
import { useAuth } from "@/lib/auth";
import { reducedMotion } from "@/lib/effects";
import { Input } from "@/components/ui";
import { FormDialog } from "@/components/biz";
import DealSheet from "./DealSheet";
import "./pipeline.css";
import { initialsOf } from "@/components/layout/Avatar";
import { isClosedStage } from "../deals";

const LABEL = { lead: "Lead", rfq: "RFQ received", quoted: "Quoted", won: "PO received", lost: "Lost" };
const reduced = reducedMotion;  // P21 H1: Motion and effects (lib/effects.js)

// a drag starts anywhere on a card except its own controls (the stage menu and buttons keep working)
const free = (e) => !e.target.closest?.("[data-no-drag]");
class CardMouse extends MouseSensor { static activators = [{ eventName: "onMouseDown", handler: ({ nativeEvent: e }) => e.button === 0 && free(e) }]; }
class CardTouch extends TouchSensor { static activators = [{ eventName: "onTouchStart", handler: ({ nativeEvent: e }) => free(e) }]; }

/** Layout helpers: `layout` is { stage: [deal id] }. */
const where = (layout, id) => Object.keys(layout).find((k) => layout[k].includes(id));
function place(layout, id, stage, index) {
  const next = {};
  for (const k of Object.keys(layout)) next[k] = layout[k].filter((x) => x !== id);
  const list = next[stage] || (next[stage] = []);
  list.splice(Math.max(0, Math.min(index, list.length)), 0, id);
  return next;
}
function merge(prev, columns, pending) {
  const stageOf = {};
  const ids = {};
  columns.forEach((c) => c.items.forEach((o) => { stageOf[o.id] = c.key; ids[o.id] = true; }));
  const next = {};
  const placed = new Set();
  columns.forEach((c) => {
    next[c.key] = (prev[c.key] || []).filter((id) => ids[id] && (stageOf[id] === c.key || pending.has(id)));
    next[c.key].forEach((id) => placed.add(id));
  });
  columns.forEach((c) => {
    const fresh = c.items.map((o) => o.id).filter((id) => !placed.has(id) && !pending.has(id));
    next[c.key] = [...fresh, ...next[c.key]];
  });
  return next;
}

const initials = (name) => (name ? initialsOf(name) : "");

function Money({ byCurrency }) {
  const entries = Object.entries(byCurrency).filter(([, v]) => v > 0);
  if (!entries.length) return <span className="text-white/55">No value yet</span>;
  return <span title={entries.map(([c, v]) => fmtMoney(v, c)).join(" + ")}>{entries.map(([c, v]) => fmtCompact(v, c)).join(" + ")}</span>;
}

function CardFace({ o, staleDays, lifted, children, onOpen }) {
  const body = (
    <>
      <p className="truncate pr-[84px] [@media(pointer:coarse)]:pr-10 text-[12px] leading-4 text-white/50">{o.customer_name}</p>
      <p className="mt-1 line-clamp-2 [@media(pointer:coarse)]:pr-9 text-[14px] font-medium leading-[1.3] text-white">{o.title}</p>
      <div className="mt-2.5 flex items-center gap-2 text-[12px]">
        <span className="text-[14px] font-semibold tabular-nums text-white">{o.value_minor ? fmtMoney(o.value_minor, o.currency) : <span className="font-normal text-white/55">No value</span>}</span>
        {o.rfq && <span className="rounded-full bg-jb/15 px-1.5 py-px text-[10px] font-semibold uppercase tracking-wide text-jb-soft">RFQ</span>}
      </div>
      <div className="mt-2.5 flex items-center gap-2 text-[12px] text-white/55">
        {o.owner?.name && (
          <span title={o.owner.name} className="grid h-[22px] w-[22px] shrink-0 place-items-center rounded-full bg-jb/20 text-[10px] font-semibold text-jb-soft">{initials(o.owner.name)}</span>
        )}
        {o.stale
          ? <span className="flex items-center gap-1.5 font-medium text-amber-300"><span className="h-1.5 w-1.5 rounded-full bg-amber-400" aria-hidden />Quiet for {staleDays}+ days</span>
          : <span className="truncate">{o.expected_close ? `Close ${new Date(o.expected_close).toLocaleDateString("en-PH", { month: "short", day: "numeric" })}` : timeAgo(o.stage_changed_at || o.updated_at)}</span>}
      </div>
    </>
  );
  return lifted ? <div className="relative p-3.5">{body}</div> : (
    <button type="button" onClick={onOpen} className="relative block w-full rounded-[16px] p-3.5 text-left outline-none focus-visible:ring-2 focus-visible:ring-jb">{body}{children}</button>
  );
}

const Card = memo(function Card({ o, staleDays, canDrag, gapBefore, lifted, settling, ctx }) {
  const movable = canDrag && o.stage !== "won";
  const { attributes, listeners, setNodeRef, setActivatorNodeRef } = useDraggable({ id: o.id, data: { deal: o }, disabled: !movable });
  const { onKeyDown, ...pointer } = listeners || {};
  const closed = isClosedStage(o.stage);
  return (
    <li data-deal-id={o.id} className={`pl-wrap ${lifted ? "is-lifted" : ""} ${settling ? "is-settling" : ""}`} style={{ marginTop: gapBefore || 0 }}>
      <div className="pl-clip">
        <div ref={setNodeRef} {...pointer} className={`pl-card relative ${o.stale ? "is-stale" : ""} ${movable ? "can-drag" : ""}`}>
          <CardFace o={o} staleDays={staleDays} onOpen={() => ctx.open(o)} />
          <div className="pl-actions absolute right-2 top-2 flex items-center [@media(pointer:coarse)]:right-0 [@media(pointer:coarse)]:top-0">
            {ctx.canCreate && !closed && (
              <button type="button" data-compact data-no-drag aria-label={`Create quotation for ${o.title}`} title="Create quotation" onClick={() => ctx.quote(o)}
                className="[@media(pointer:coarse)]:hidden grid h-7 w-7 place-items-center rounded-full text-white/55 hover:bg-white/10 hover:text-white"><FilePlus2 size={14} /></button>
            )}
            {ctx.canIntel && (
              <button type="button" data-compact data-no-drag aria-label={`Open deal analysis for ${o.title}`} title="Open deal analysis" onClick={() => ctx.analysis(o)}
                className="[@media(pointer:coarse)]:hidden grid h-7 w-7 place-items-center rounded-full text-white/55 hover:bg-white/10 hover:text-white"><ArrowUpRight size={15} /></button>
            )}
            {ctx.canEdit && o.stage !== "won" && (
              <span data-no-drag className="relative grid h-7 w-7 [@media(pointer:coarse)]:h-11 [@media(pointer:coarse)]:w-11 place-items-center rounded-full text-white/55 hover:bg-white/10 hover:text-white focus-within:ring-2 focus-within:ring-jb">
                <MoreHorizontal size={15} aria-hidden />
                <select data-compact aria-label={`Move ${o.title} to another stage`} value="" onChange={(e) => e.target.value && ctx.moveTo(o, e.target.value)}
                  className="absolute inset-0 h-full w-full cursor-pointer appearance-none bg-transparent opacity-0 [&>option]:text-black">
                  <option value="">Move to</option>
                  {Object.keys(LABEL).filter((k) => k !== "won" && k !== o.stage).map((k) => <option key={k} value={k}>{ctx.labels[k]}</option>)}
                </select>
              </span>
            )}
            {movable && (
              <button type="button" ref={setActivatorNodeRef} {...attributes} onKeyDown={onKeyDown}
                aria-label={`Move ${o.title}. Press Space to lift, the arrow keys to move, Space to drop.`}
                className="grid h-7 w-7 place-items-center rounded-full text-white/45 hover:bg-white/10 hover:text-white [@media(pointer:coarse)]:hidden"><GripVertical size={14} aria-hidden /></button>
            )}
          </div>
        </div>
      </div>
    </li>
  );
});

function Column({ col, items, deals, staleDays, canDrag, slot, ctx, activeId, settling, dragging, listRef, colRef, loaded, filtered }) {
  const target = slot?.stage === col.key;
  const closedHint = dragging && target && (col.key === "won" || col.key === "lost");
  const blocked = dragging && col.key === "won";
  const gapH = slot?.height || 0;
  // SALES-25: the board loads the most recent deals per column; say so only when the column holds more than that
  // (a filter that hides deals is not "showing some of them": an empty filtered column says "No matching deals")
  const hidden = Math.max(0, col.count - loaded);
  return (
    <section ref={colRef} data-col={col.key} aria-label={col.label}
      className={`pl-col pl-col-snap flex h-full w-[84vw] shrink-0 flex-col rounded-[22px] bg-white/[0.04] md:w-[296px] ${target && !blocked ? "is-target" : ""} ${blocked ? "is-blocked" : ""}`}>
      <header className="px-4 pb-2 pt-3.5">
        <div className="flex items-center gap-2">
          <h2 className="text-[15px] font-semibold tracking-tight text-white">{col.label}</h2>
          <span className="rounded-full bg-white/10 px-2 py-px text-[12px] font-medium tabular-nums text-white/65">{col.count}</span>
          {ctx.canCreate && col.key !== "won" && col.key !== "lost" && (
            <button type="button" aria-label={`Add a deal to ${col.label}`} title={`Add a deal to ${col.label}`} onClick={() => ctx.add(col.key)}
              className="ml-auto grid h-7 w-7 place-items-center rounded-full text-white/55 transition hover:bg-white/10 hover:text-white active:scale-90"><Plus size={16} /></button>
          )}
        </div>
        <p className="mt-0.5 text-[13px] tabular-nums text-white/50"><Money byCurrency={col.value_by_currency} /></p>
        <p className="h-4 text-[12px] leading-4 text-jb-soft" aria-hidden>
          {closedHint ? (col.key === "won" ? "Moves here when the customer's PO is recorded" : "Release to say why it was lost") : ""}
        </p>
      </header>
      <ul ref={listRef} className="pl-list min-h-0 flex-1 overflow-y-auto px-2.5 pb-3 pt-1">
        {items.map((id, i) => (
          <Card key={id} o={deals[id]} staleDays={staleDays} canDrag={canDrag} ctx={ctx} lifted={id === activeId} settling={id === settling}
            gapBefore={target && !blocked && slot.index === visibleIndex(items, activeId, i) ? gapH : 0} />
        ))}
        <li aria-hidden className="pl-tail" style={{ height: target && !blocked && slot.index >= items.filter((x) => x !== activeId).length ? gapH : 0 }} />
        {!items.length && !(target && !blocked) && (
          <li className="pl-in grid place-items-center px-4 py-10 text-center text-[13px] text-white/35">
            {filtered ? "No matching deals" : dragging ? "Drop a deal here" : `Nothing in ${col.label} yet`}
          </li>
        )}
        {hidden > 0 && <li className="px-2 py-2 text-center text-[12px] text-white/35">{filtered ? `Searched the ${loaded} most recent of ${col.count}.` : `Showing the ${loaded} most recent of ${col.count}.`}</li>}
      </ul>
    </section>
  );
}

/** Index of item `i` among the items that are not lifted (the lifted card takes no room, so slot numbers skip it). */
function visibleIndex(items, activeId, i) {
  if (items[i] === activeId) return -1;
  let n = 0;
  for (let j = 0; j < i; j++) if (items[j] !== activeId) n++;
  return n;
}

export default function Board({ data, reload, onSaved, filter, onAdd, onLost }) {
  const nav = useNavigate();
  const { can } = useAuth();
  const canEdit = can("sales", "edit");
  const canCreate = can("sales", "create");
  const canIntel = can("intel", "view");

  const deals = useMemo(() => {
    const m = {};
    (data?.columns || []).forEach((c) => c.items.forEach((o) => { m[o.id] = o; }));
    return m;
  }, [data]);
  const labels = useMemo(() => Object.fromEntries((data?.columns || []).map((c) => [c.key, c.label])), [data]);

  const labelsRef = useRef(labels);
  labelsRef.current = labels;
  const pending = useRef(new Set());
  const [layout, setLayout] = useState({});
  const layoutRef = useRef(layout);
  layoutRef.current = layout;
  useEffect(() => { if (data) setLayout((prev) => merge(prev, data.columns, pending.current)); }, [data]);

  const [activeId, setActiveId] = useState(null);
  const [slot, setSlot] = useState(null);
  const slotRef = useRef(null);
  const [settling, setSettling] = useState(null);
  const settleRef = useRef(null);
  const [instant, setInstant] = useState(false);
  const [lostAsk, setLostAsk] = useState(null);
  const [reason, setReason] = useState("");
  const [say, setSay] = useState("");
  const [sp] = useSearchParams();
  const [openId, setOpenId] = useState(() => sp.get("deal"));  // /sales?deal=<id> opens that deal (first screens link here)
  const lastDrag = useRef(0);

  const boardRef = useRef(null);
  const overlayRef = useRef(null);
  const colEls = useRef({});
  const listEls = useRef({});
  const raf = useRef(0);
  const activeRef = useRef(null);

  const sensors = useSensors(
    useSensor(CardMouse, { activationConstraint: { distance: 6 } }),
    useSensor(CardTouch, { activationConstraint: { delay: 240, tolerance: 8 } }),
    useSensor(KeyboardSensor, { coordinateGetter: keyboardCoords(overlayRef) }),
  );

  const matches = useCallback((o) => {
    if (filter.stale && !o.stale) return false;
    const q = filter.q.trim().toLowerCase();
    return !q || `${o.title} ${o.customer_name} ${o.number || ""} ${o.owner?.name || ""}`.toLowerCase().includes(q);
  }, [filter]);
  const filtered = !!filter.q.trim() || !!filter.stale;

  // header numbers follow the layout, so a drop shows in the totals straight away
  const columns = useMemo(() => {
    if (!data) return [];
    const loc = {};
    Object.keys(layout).forEach((k) => layout[k].forEach((id) => { loc[id] = k; }));
    const cols = Object.fromEntries(data.columns.map((c) => [c.key, { ...c, value_by_currency: { ...c.value_by_currency } }]));
    Object.values(deals).forEach((d) => {
      const to = loc[d.id];
      if (!to || to === d.stage || !cols[to] || !cols[d.stage]) return;
      cols[d.stage].count -= 1; cols[to].count += 1;
      const a = cols[d.stage].value_by_currency; const b = cols[to].value_by_currency;
      a[d.currency] = (a[d.currency] || 0) - (d.value_minor || 0);
      b[d.currency] = (b[d.currency] || 0) + (d.value_minor || 0);
    });
    return data.columns.map((c) => cols[c.key]);
  }, [data, layout, deals]);

  // ---- saving a move: instant on screen, quietly put back if the server says no
  const move = useCallback(async (deal, stage, index, extra = {}, quiet = false) => {
    const from = where(layoutRef.current, deal.id);
    const fromIndex = layoutRef.current[from]?.indexOf(deal.id) ?? 0;
    pending.current.add(deal.id);
    setLayout((l) => place(l, deal.id, stage, index));
    try {
      await api.patch(`/opportunities/${deal.id}`, { stage, ...extra });
      const text = `${deal.title} moved to ${labels[stage] || LABEL[stage]}`;
      if (quiet || stage === "lost") toast.success(text);
      else toast.success(text, { action: { label: "Undo", onClick: () => move(deal, from, fromIndex, {}, true) } });
      await reload();
      onSaved?.();
    } catch (e) {
      setLayout((l) => place(l, deal.id, from, fromIndex));
      toast.error(errorText(e));
    } finally {
      pending.current.delete(deal.id);
    }
  }, [labels, reload, onSaved]);

  const askLost = useCallback((deal) => { setReason(""); setLostAsk(deal); }, []);
  const moveTo = useCallback((deal, stage) => (stage === "lost" ? askLost(deal) : move(deal, stage, 0)), [askLost, move]);

  const ctx = useMemo(() => ({
    labels, canEdit, canCreate, canIntel, moveTo,
    add: onAdd,
    open: (o) => { if (Date.now() - lastDrag.current > 350) setOpenId(o.id); },
    quote: (o) => nav(`/sales/quotations/new?customer=${o.customer_code}&opportunity=${o.id}`),
    analysis: (o) => nav(`/intel/deals?opp=${o.id}`),
  }), [labels, canEdit, canCreate, canIntel, moveTo, onAdd, nav]);

  // ---- while a card is lifted: work out the column and slot under it, and scroll toward the edges
  const track = useCallback(() => {
    raf.current = requestAnimationFrame(track);
    const el = overlayRef.current; const board = boardRef.current;
    if (!el || !board || !activeRef.current) return;
    const r = el.getBoundingClientRect();
    const cx = r.left + r.width / 2; const cy = r.top + r.height / 2;
    const b = board.getBoundingClientRect();
    const edge = 72;
    const ease = (d) => Math.round(3 + Math.min(1, d / edge) * 9);
    if (cx > b.right - edge) board.scrollLeft += ease(cx - (b.right - edge));
    else if (cx < b.left + edge) board.scrollLeft -= ease(b.left + edge - cx);
    let stage = null; let best = Infinity;
    for (const [k, c] of Object.entries(colEls.current)) {
      if (!c) continue;
      const cr = c.getBoundingClientRect();
      const d = cx < cr.left ? cr.left - cx : cx > cr.right ? cx - cr.right : 0;
      if (d < best) { best = d; stage = k; }
    }
    if (!stage || best > 120) { if (slotRef.current) { slotRef.current = null; setSlot(null); } return; }
    const list = listEls.current[stage];
    if (list) {
      const lr = list.getBoundingClientRect();
      if (cy > lr.bottom - 56) list.scrollTop += ease(cy - (lr.bottom - 56));
      else if (cy < lr.top + 56) list.scrollTop -= ease(lr.top + 56 - cy);
    }
    let index = 0;
    list?.querySelectorAll(":scope > .pl-wrap:not(.is-lifted)").forEach((w) => {
      const wr = w.getBoundingClientRect();
      if (cy > wr.top + wr.height / 2) index += 1;
    });
    const cur = slotRef.current;
    if (!cur || cur.stage !== stage || cur.index !== index) {
      const next = { stage, index, height: activeRef.current.height };
      slotRef.current = next;
      setSlot(next);
      setSay(`${labelsRef.current[stage] || stage}, position ${index + 1} of ${(list?.querySelectorAll(":scope > .pl-wrap:not(.is-lifted)").length || 0) + 1}.`);
    }
  }, []);

  useEffect(() => () => cancelAnimationFrame(raf.current), []);

  const onDragStart = ({ active }) => {
    const deal = deals[active.id];
    const rect = active.rect.current.initial;
    activeRef.current = { id: active.id, height: (rect?.height || 120) + 5, stage: where(layoutRef.current, active.id) };
    const items = layoutRef.current[activeRef.current.stage] || [];
    const first = { stage: activeRef.current.stage, index: items.filter((x) => !filtered || matches(deals[x]) || x === active.id).indexOf(active.id), height: activeRef.current.height };
    slotRef.current = first;
    setSlot(first);
    setActiveId(active.id);
    setSay(`Picked up ${deal?.title}. ${labels[first.stage]}, position ${first.index + 1}.`);
    cancelAnimationFrame(raf.current);
    raf.current = requestAnimationFrame(track);
  };

  const stop = () => {
    lastDrag.current = Date.now();
    cancelAnimationFrame(raf.current);
    activeRef.current = null;
  };

  const settle = (id) => {
    settleRef.current = id;
    setSettling(id);
    setInstant(true);
    setTimeout(() => { if (settleRef.current === id) { settleRef.current = null; setSettling(null); setInstant(false); } }, 700);
  };

  const onDragEnd = () => {
    const id = activeRef.current?.id;
    const s = slotRef.current;
    stop();
    if (!id) return;
    settle(id);
    setActiveId(null); setSlot(null); slotRef.current = null;
    const deal = deals[id];
    const from = where(layoutRef.current, id);
    if (!s || !deal) { setSay(`Dropped ${deal?.title}. Nothing moved.`); return; }
    // slot numbers count the visible, un-lifted cards; turn that into a place in the full column list
    const all = (layoutRef.current[s.stage] || []).filter((x) => x !== id);
    const vis = all.filter((x) => !filtered || matches(deals[x]));
    const index = s.index >= vis.length ? all.length : all.indexOf(vis[s.index]);
    if (s.stage === from) {
      setLayout((l) => place(l, id, s.stage, index));
      setSay(`Dropped ${deal.title} in ${labels[s.stage]}.`);
      return;
    }
    if (s.stage === "won") {
      toast.error("A deal moves to PO received when the customer's PO is recorded on its quotation.", {
        action: deal.quotation_ids?.length ? { label: "Open quote", onClick: () => nav(`/sales/quotations/${deal.quotation_ids.at(-1)}`) } : undefined,
      });
      setSay("That deal can't move to PO received by hand.");
      return;
    }
    if (s.stage === "lost") { askLost(deal); return; }
    setSay(`Moved ${deal.title} to ${labels[s.stage]}.`);
    move(deal, s.stage, index);
  };

  const onDragCancel = () => {
    const id = activeRef.current?.id;
    stop();
    if (id) settle(id);
    setActiveId(null); setSlot(null); slotRef.current = null;
    setSay("Move cancelled.");
  };

  // the lifted card glides into the slot it was dropped in (or back where it came from)
  const dropAnimation = async ({ active, dragOverlay }) => {
    const id = active.id;
    const finish = () => { if (settleRef.current === id) { settleRef.current = null; setSettling(null); requestAnimationFrame(() => setInstant(false)); } };
    try {
      const target = document.querySelector(`[data-deal-id="${CSS.escape(String(id))}"] .pl-card`);
      if (!target || reduced()) return;
      const a = dragOverlay.node.getBoundingClientRect();
      const t = target.getBoundingClientRect();
      const run = dragOverlay.node.animate(
        [{ translate: "0px 0px" }, { translate: `${t.left - a.left}px ${t.top - a.top}px` }],
        { duration: 260, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "forwards" });
      const lift = dragOverlay.node.querySelector(".pl-lifted");
      lift?.animate([{ transform: "scale(1.03)" }, { transform: "scale(1)" }], { duration: 260, easing: "ease-out", fill: "forwards" });
      await run.finished;
    } finally { finish(); }
  };

  const activeDeal = activeId ? deals[activeId] : null;
  const dragging = !!activeId;

  return (
    <>
      <div ref={boardRef} data-testid="pipeline-board" className={`pl-board ${dragging ? "" : "pl-snap"} -mx-1 flex h-[max(520px,calc(100dvh-150px))] gap-3 overflow-x-auto px-1 pb-2 ${instant ? "is-instant" : ""}`}>
        <DndContext sensors={sensors} autoScroll={false} collisionDetection={() => []} onDragStart={onDragStart} onDragEnd={onDragEnd} onDragCancel={onDragCancel}
          accessibility={{ announcements: { onDragStart: () => undefined, onDragOver: () => undefined, onDragEnd: () => undefined, onDragCancel: () => undefined },
            screenReaderInstructions: { draggable: "Press Space to lift this deal, the arrow keys to move it between stages, and Space to drop it. Escape cancels." } }}>
          {columns.map((col) => {
            const ids = (layout[col.key] || []).filter((id) => deals[id] && (!filtered || matches(deals[id]) || id === activeId));
            return (
              <Column key={col.key} col={col} items={ids} deals={deals} staleDays={data.stale_days} canDrag={canEdit} slot={slot} ctx={ctx}
                activeId={activeId} settling={settling} dragging={dragging} filtered={filtered} loaded={(layout[col.key] || []).filter((id) => deals[id]).length}
                colRef={(el) => { colEls.current[col.key] = el; }} listRef={(el) => { listEls.current[col.key] = el; }} />
            );
          })}
          <DragOverlay dropAnimation={dropAnimation} zIndex={60}>
            {activeDeal && (
              <div ref={overlayRef}>
                <div className="pl-card pl-lifted"><CardFace o={activeDeal} staleDays={data.stale_days} lifted /></div>
              </div>
            )}
          </DragOverlay>
        </DndContext>
      </div>
      <DealSheet deal={openId ? deals[openId] : null} stageLabel={openId ? labels[deals[openId]?.stage] : ""} canCreate={canCreate} canIntel={canIntel} canEdit={canEdit} stages={labels}
        onStage={(d, st) => moveTo(d, st)} onChanged={reload} onClose={() => setOpenId(null)} />
      <div role="status" aria-live="polite" className="sr-only">{say}</div>
      <FormDialog open={!!lostAsk} onOpenChange={(o) => !o && setLostAsk(null)} title={lostAsk ? `Mark "${lostAsk.title}" lost` : ""} submitLabel="Mark lost"
        onSubmit={() => { const d = lostAsk; setLostAsk(null); move(d, "lost", 0, { lost_reason: reason }); }}>
        <Input label="Why was it lost?" required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Customer chose a competitor" />
      </FormDialog>
    </>
  );
}

/** Keyboard drag: left and right jump to the next stage, up and down step through the cards. */
function keyboardCoords(overlayRef) {
  return (event, { currentCoordinates }) => {
    const code = event.code;
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(code)) return undefined;
    const ov = overlayRef.current?.getBoundingClientRect();
    if (!ov) return undefined;
    event.preventDefault();
    const cols = [...document.querySelectorAll("[data-col]")];
    const cx = ov.left + ov.width / 2;
    let i = cols.findIndex((c) => { const r = c.getBoundingClientRect(); return cx >= r.left && cx <= r.right; });
    if (i < 0) i = 0;
    if (code === "ArrowUp" || code === "ArrowDown") {
      return { x: currentCoordinates.x, y: currentCoordinates.y + (code === "ArrowDown" ? 1 : -1) * (ov.height + 8) };
    }
    const j = Math.max(0, Math.min(cols.length - 1, i + (code === "ArrowRight" ? 1 : -1)));
    cols[j].scrollIntoView({ block: "nearest", inline: "center", behavior: "auto" });
    const r = cols[j].getBoundingClientRect();
    const list = cols[j].querySelector("ul")?.getBoundingClientRect();
    return { x: r.left + (r.width - ov.width) / 2, y: Math.max(list?.top ?? currentCoordinates.y, Math.min(currentCoordinates.y, (list?.bottom ?? currentCoordinates.y) - ov.height)) };
  };
}
