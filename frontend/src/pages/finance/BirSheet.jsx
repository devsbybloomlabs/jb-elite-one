/**
 * A BIR form drawn on its paper (P15D). The backend lays each form out once (finance/bir_sheets.py) as rectangles, rules, text
 * and "value" boxes in points on an 8.5 x 13 inch sheet; the PDF draws the same list, so screen, print and PDF agree.
 * Black on white whatever the app theme. Values fill the boxes (one character per box, digits in an amount, a ticked
 * choice); when `editable`, a box opens an editor and an edit is kept as a pending override until the draft is saved.
 */
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { toast } from "sonner";
import { toMinor } from "@/components/biz";
import { amt } from "./kit";
import "./bir.css";

const FONT = "Helvetica, Arial, 'Liberation Sans', sans-serif";
const ASC = 0.93;

const chars = (value, fmt) => {
  const s = value === null || value === undefined ? "" : String(value);
  return fmt === "digits" ? s.replace(/\D/g, "") : s.toUpperCase();
};

const amountDigits = (value, kind) => {
  if (value === null || value === undefined || value === "") return ["", "", false];
  if (kind === "pct") {
    const x = Number(value), whole = Math.trunc(Math.abs(x)), frac = Math.round((Math.abs(x) - whole) * 100);
    return [String(whole), frac ? String(frac).padStart(2, "0") : "", x < 0];
  }
  const n = Number(value), a = Math.abs(n);
  return [String(Math.trunc(a / 100)), String(a % 100).padStart(2, "0"), n < 0];
};

/** The part of the page a value box occupies, for the click target. */
function bbox(it) {
  if (it.st === "comb") {
    const first = it.slots[0];
    return { x: first[0], y: it.y, w: Math.max(...it.slots.map((s) => s[0] + s[1])) - first[0], h: it.h };
  }
  if (it.st === "amt") return { x: it.ints[0][0], y: it.y, w: it.decs[it.decs.length - 1][0] + it.decs[it.decs.length - 1][1] - it.ints[0][0], h: it.h };
  if (it.st === "txt") return { x: it.x, y: it.y, w: it.w, h: it.h };
  const xs = it.choices.map((c) => c.x), ys = it.choices.map((c) => c.y);
  return { x: Math.min(...xs), y: Math.min(...ys), w: Math.max(...it.choices.map((c) => c.x + c.s)) - Math.min(...xs), h: Math.max(...it.choices.map((c) => c.s)) };
}

function Text({ it }) {
  const { x, y, s, sz, b, i, a, w, fill } = it;
  const anchor = a === "c" && w ? "middle" : a === "r" && w ? "end" : "start";
  const ax = a === "c" && w ? x + w / 2 : a === "r" && w ? x + w : x;
  return <text x={ax} y={y + sz * ASC} fontSize={sz} fontWeight={b ? 700 : 400} fontStyle={i ? "italic" : "normal"} textAnchor={anchor} fill={fill || "#000"}>{s}</text>;
}

function Put({ ch, cx, top, hh, sz }) {
  return <text x={cx} y={top + hh / 2 + sz * 0.36} fontSize={sz} fontWeight={700} textAnchor="middle">{ch}</text>;
}

function Value({ it, value, kind }) {
  if (it.st === "comb") {
    const text = chars(value, it.fmt), rows = it.rows || 1, rh = it.h / rows;
    return text.slice(0, it.per * rows).split("").map((ch, i) => <Put key={i} ch={ch} cx={it.slots[i][0] + it.slots[i][1] / 2} top={it.y + Math.floor(i / it.per) * rh} hh={rh} sz={it.sz} />);
  }
  if (it.st === "amt") {
    const [whole, dec, neg] = amountDigits(value, kind);
    const out = [];
    whole.slice(-it.ints.length).split("").reverse().forEach((ch, k) => {
      const [x, w] = it.ints[it.ints.length - 1 - k];
      out.push(<Put key={`i${k}`} ch={ch} cx={x + w / 2} top={it.y} hh={it.h} sz={it.sz} />);
    });
    if (neg && whole.length < it.ints.length) {
      const [x, w] = it.ints[it.ints.length - 1 - whole.length];
      out.push(<Put key="neg" ch="-" cx={x + w / 2} top={it.y} hh={it.h} sz={it.sz} />);
    }
    dec.slice(0, 2).split("").forEach((ch, k) => out.push(<Put key={`d${k}`} ch={ch} cx={it.decs[k][0] + it.decs[k][1] / 2} top={it.y} hh={it.h} sz={it.sz} />));
    return out;
  }
  if (it.st === "pick") {
    return it.choices.map((c, i) => {
      const hit = c.label === "" ? !!value : String(value || "").trim().toLowerCase() === c.label.toLowerCase();
      return hit ? <path key={i} d={`M${c.x + 1.2} ${c.y + 1.2}L${c.x + c.s - 1.2} ${c.y + c.s - 1.2}M${c.x + 1.2} ${c.y + c.s - 1.2}L${c.x + c.s - 1.2} ${c.y + 1.2}`} stroke="#000" strokeWidth={0.9} /> : null;
    });
  }
  const s = value === null || value === undefined ? "" : String(it.upper ? String(value).toUpperCase() : value);
  const mid = it.a === "c";
  return <text x={mid ? it.x + it.w / 2 : it.x} y={it.y + it.h / 2 + it.sz * 0.36} fontSize={it.sz} textAnchor={mid ? "middle" : "start"} textLength={s.length * it.sz * 0.52 > it.w ? it.w : undefined} lengthAdjust="spacingAndGlyphs">{s}</text>;
}

function Page({ page, w, h, values, kinds, pending, overridden, editable, onEdit, onReset, items }) {
  const [editing, setEditing] = useState(null);
  const [text, setText] = useState("");
  const vals = page.items.filter((it) => it.t === "val");
  const current = (key) => (pending && pending[key] !== undefined ? pending[key] : values[key]);
  const label = (key) => (items[key] ? `Item ${items[key].no}: ${items[key].label}` : key);
  // what the boxes read, as text: for screen readers and for checking a figure without reading boxes
  const shown = (key) => {
    const v = current(key);
    if (v === null || v === undefined || v === "") return "";
    return kinds[key] === "money" ? amt(v) : kinds[key] === "pct" ? `${v}%` : String(v);
  };

  const start = (it) => {
    const kind = kinds[it.key] || "text", v = current(it.key);
    setText(kind === "money" ? (Number(v || 0) / 100).toFixed(2) : v === null || v === undefined ? "" : String(v));
    setEditing(it.key);
  };
  const commit = (it) => {
    setEditing(null);
    const kind = kinds[it.key] || "text";
    let v = text;
    if (kind === "money") { v = toMinor(text); if (Number.isNaN(v)) return toast.error("Type an amount like 1,234.56"); }
    else if (kind === "int") { v = parseInt(text, 10); if (Number.isNaN(v)) return toast.error("Type a whole number"); }
    else if (kind === "pct") { v = Number(text); if (Number.isNaN(v)) return toast.error("Type a percentage"); }
    if (v !== current(it.key)) onEdit(it.key, v);
  };

  return (
    <div className="bir-page" style={{ width: `${w}pt`, height: `${h}pt` }}>
      <svg width={`${w}pt`} height={`${h}pt`} viewBox={`0 0 ${w} ${h}`} fontFamily={FONT} role="img" aria-label={page.label}>
        <rect x="0" y="0" width={w} height={h} fill="#fff" />
        {page.items.map((it, n) => {
          if (it.t === "rect") return <rect key={n} x={it.x} y={it.y} width={it.w} height={it.h} fill={it.fill || "none"} stroke={it.sw ? "#000" : "none"} strokeWidth={it.sw} />;
          if (it.t === "line") return <line key={n} x1={it.x1} y1={it.y1} x2={it.x2} y2={it.y2} stroke="#000" strokeWidth={it.sw} />;
          if (it.t === "circle") return <circle key={n} cx={it.x} cy={it.y} r={it.r} fill="none" stroke="#000" strokeWidth={0.6} />;
          if (it.t === "text") return <Text key={n} it={it} />;
          return <Value key={n} it={it} value={current(it.key)} kind={kinds[it.key]} />;
        })}
      </svg>
      {editable && vals.filter((it) => items[it.key]).map((it, n) => {
        const b = bbox(it), over = overridden.has(it.key) || (pending && pending[it.key] !== undefined);
        const box = { left: `${b.x - 1}pt`, top: `${b.y - 1}pt`, width: `${b.w + 2}pt`, height: `${b.h + 2}pt` };
        if (it.st === "pick") {
          return it.choices.map((c, i) => (
            <button key={`${n}-${i}`} type="button" className="bir-hit" aria-label={`${label(it.key)}: ${c.label || "tick"}`} data-value={shown(it.key)} title={label(it.key)}
              style={{ left: `${c.x - 1}pt`, top: `${c.y - 1}pt`, width: `${c.s + 2}pt`, height: `${c.s + 2}pt` }}
              onClick={() => {
                const cur = String(current(it.key) || "");
                onEdit(it.key, c.label === "" ? (cur ? "" : "Yes") : cur.toLowerCase() === c.label.toLowerCase() ? "" : c.label);
              }} />
          ));
        }
        if (editing === it.key) {
          return <input key={n} autoFocus onFocus={(e) => e.target.select()} aria-label={label(it.key)} value={text} onChange={(e) => setText(e.target.value)} onBlur={() => commit(it)}
            onKeyDown={(e) => { if (e.key === "Enter") commit(it); if (e.key === "Escape") setEditing(null); }}
            className="bir-edit" style={{ left: `${b.x - 1}pt`, top: `${b.y - 2}pt`, width: `${Math.max(b.w + 2, 120)}pt`, height: `${b.h + 4}pt` }} />;
        }
        return (
          <span key={n}>
            <button type="button" className={`bir-hit${over ? " bir-over" : ""}`} aria-label={label(it.key)} data-value={shown(it.key)} title={`${label(it.key)}${over ? " (edited by hand)" : ""}`} style={box} onClick={() => start(it)} />
            {over && onReset && (
              <button type="button" className="bir-reset" aria-label={`Reset item ${items[it.key].no} to the computed value`} style={{ left: `${b.x + b.w + 1}pt`, top: `${b.y - 6}pt` }} onClick={() => onReset(it.key)}>
                <RotateCcw size={9} />
              </button>
            )}
          </span>
        );
      })}
    </div>
  );
}

/** All pages of one form. `parts` is the view's fields, for values, kinds and the label each box gets. */
export default function BirSheet({ sheet, parts, pending, editable = false, onEdit, onReset, fit = true }) {
  const values = {}, kinds = {}, items = {}, overridden = new Set();
  parts.forEach((p) => p.fields.forEach((f) => {
    values[f.key] = f.value; kinds[f.key] = f.kind; items[f.key] = f;
    if (f.overridden) overridden.add(f.key);
  }));
  const box = useRef(null);
  const [scale, setScale] = useState(1);
  const [big, setBig] = useState(false);   // phones: fit-to-width is too small to read, so offer a readable size that scrolls sideways
  useLayoutEffect(() => {
    if (!fit || !box.current) return undefined;
    const set = () => setScale(Math.min(1, (box.current.clientWidth || 816) / (sheet.w * (96 / 72))));
    set();
    const ro = new ResizeObserver(set);
    ro.observe(box.current);
    return () => ro.disconnect();
  }, [fit, sheet.w]);
  return (
    <div ref={box} className="bir-sheets" data-form-sheet>
      {fit && (scale < 0.7 || big) && (
        <button type="button" onClick={() => setBig((b) => !b)} className="sticky left-0 mb-2 inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-white/10 px-3.5 text-sm font-semibold text-white">
          {big ? <><ZoomOut size={15} /> Fit to screen</> : <><ZoomIn size={15} /> Enlarge to read</>}
        </button>
      )}
      <div style={{ zoom: big ? 0.95 : scale }}>
        {sheet.pages.map((pg, i) => (
          <Page key={i} page={pg} w={sheet.w} h={sheet.h} values={values} kinds={kinds} items={items} pending={pending} overridden={overridden}
            editable={editable} onEdit={onEdit} onReset={onReset} />
        ))}
      </div>
    </div>
  );
}

/** The same pages for the printer, mounted straight under <body> so the app around it can be hidden (see bir.css). */
export function BirPrint({ sheet, parts, pending }) {
  const [host, setHost] = useState(null);
  useEffect(() => {
    const el = document.createElement("div");
    el.className = "bir-print-root";
    document.body.appendChild(el);
    setHost(el);
    return () => el.remove();
  }, []);
  return host ? createPortal(<BirSheet sheet={sheet} parts={parts} pending={pending} fit={false} />, host) : null;
}
