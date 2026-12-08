/** Shared pieces for the Manager.io-style accounting area (P12). Styles live in manager.css under `.mgr`. */
import { createContext, useContext, useState } from "react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/utils";

export const AcctContext = createContext({ companyId: null, company: null, reloadTabs: () => {} });
export const useAcct = () => useContext(AcctContext);

const nf = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
/** Manager shows plain amounts (1,234.56), negatives in brackets, and "-" for zero in reports. */
export const num = (minor, { dash = false } = {}) => {
  const v = Number(minor || 0);
  if (dash && v === 0) return "-";
  const s = nf.format(Math.abs(v) / 100);
  return v < 0 ? `(${s})` : s;
};

/** Content panel: the gray strip with a faded title and the toolbar, then the body. */
export function Box({ title, tools, children, className, bodyClassName }) {
  return (
    <div className={cn("mgr-box", className)}>
      <div className="mgr-strip mgr-noprint">
        {title && <span className="mgr-title">{title}</span>}
        {tools}
      </div>
      <div className={cn("mgr-content", bodyClassName)}>{children}</div>
    </div>
  );
}

/** Manager's plain bordered button; `to` renders a link. */
export function MgrButton({ to, primary, small, className, children, ...rest }) {
  const cls = cn("mgr-btn", primary && "primary", small && "small", className);
  if (to) return <Link to={to} className={cls} {...rest}>{children}</Link>;
  return <button type="button" className={cls} {...rest}>{children}</button>;
}

/** A blue amount that drills down to the account's transactions. */
export function AmountLink({ minor, to, dash }) {
  if (!to) return <span className="tabular">{num(minor, { dash })}</span>;
  return <Link to={to} className="tabular">{num(minor, { dash })}</Link>;
}

/** Summary card: yellow header with the group total, then one row per account. */
export function SummaryCard({ label, less, total, rows, linkFor }) {
  return (
    <div className="mgr-card" data-testid={`summary-${label.toLowerCase().replace(/\s+/g, "-")}`}>
      <div className="mgr-card-head">
        <span>{less && <span className="less">Less</span>}{less ? " " : ""}{label}</span>
        <span className="tabular">{num(total)}</span>
      </div>
      {rows.length > 0 && (
        <div className="mgr-card-body">
          {rows.map((r) => (
            <div key={r.account || r.name} className="mgr-card-row">
              <span>{r.name}</span>
              <AmountLink minor={r.amount_minor} to={r.account ? linkFor(r.account) : null} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** A yellow total bar (Gross Profit, Net Profit). */
export function TotalBar({ label, minor }) {
  return (
    <div className="mgr-card-total">
      <span>{label}</span>
      <span className="tabular">{num(minor)}</span>
    </div>
  );
}

export function Loading({ error }) {
  return <p className="py-6 text-center" style={{ color: error ? "#a12a22" : "#888" }}>{error || "Loading..."}</p>;
}

/** Manager's status pill: green paid, yellow due soon, red overdue. */
export function DueStatus({ status, dueDate, daysOverdue, today }) {
  if (status === "paid") return <span className="mgr-pill green">Paid</span>;
  if (status === "void" || status === "voiding") return <span className="mgr-pill gray">Void</span>;
  if (status === "draft") return <span className="mgr-pill gray">Draft</span>;
  if (daysOverdue > 0) return <span className="mgr-pill red">Overdue {daysOverdue} day{daysOverdue === 1 ? "" : "s"}</span>;
  if (!dueDate) return <span className="mgr-pill gray">{status}</span>;
  const days = Math.round((new Date(dueDate) - new Date(today)) / 86400000);
  return <span className="mgr-pill yellow">{days <= 0 ? "Due today" : `Due in ${days} day${days === 1 ? "" : "s"}`}</span>;
}

/** Manager list screen: New button, search, Edit Columns, rows with a View link, totals row.
 * columns: [{ key, label, num, total, render(row), hide }]. Hidden columns are remembered per list. */
export function MgrList({ id, title, newTo, newLabel, rows, columns, search, onSearch, viewTo, loading, error, tools, footer }) {
  const { company } = useAcct();
  const foreignNote = company && rows?.some((r) => r.currency && r.currency !== company.currency) ? ` (${company.currency} only)` : "";
  const storeKey = `mgr_cols_${id}`;
  const [hidden, setHidden] = useState(() => {
    try { return new Set(JSON.parse(localStorage.getItem(storeKey) || "null") || columns.filter((c) => c.hide).map((c) => c.key)); }
    catch { return new Set(); }
  });
  const [picking, setPicking] = useState(false);
  const toggle = (k) => {
    const next = new Set(hidden);
    next.has(k) ? next.delete(k) : next.add(k);
    setHidden(next);
    try { localStorage.setItem(storeKey, JSON.stringify([...next])); } catch { /* private mode */ }
  };
  const cols = columns.filter((c) => !hidden.has(c.key));
  const hasTotals = cols.some((c) => c.total);
  return (
    <Box title={title} tools={<>
      {newTo && <MgrButton to={newTo} primary data-testid="mgr-new">{newLabel}</MgrButton>}
      {tools}
      <span style={{ marginLeft: "auto" }} />
      {onSearch && <input type="search" placeholder="Search" aria-label={`Search ${title}`} value={search}
        onChange={(e) => onSearch(e.target.value)} style={{ width: 200 }} />}
      <MgrButton small onClick={() => setPicking((p) => !p)} aria-expanded={picking}>Edit Columns</MgrButton>
    </>}>
      {picking && (
        <div className="mb-3 flex flex-wrap gap-x-4 gap-y-1 border-b pb-3" style={{ borderColor: "#eee" }}>
          {columns.map((c) => (
            <label key={c.key} className="flex items-center gap-1.5">
              <input type="checkbox" checked={!hidden.has(c.key)} onChange={() => toggle(c.key)} />{c.label}
            </label>
          ))}
        </div>
      )}
      {error ? <Loading error={error} /> : loading && !rows ? <Loading /> : (
        <div className="overflow-x-auto">
          <table className="mgr-table" data-testid={`list-${id}`}>
            <thead>
              <tr>{viewTo && <th style={{ width: 1 }} />}{cols.map((c) => <th key={c.key} className={c.num ? "num" : ""}>{c.label}</th>)}</tr>
            </thead>
            <tbody>
              {(rows || []).map((r) => (
                <tr key={r.id || r.code}>
                  {viewTo && <td><Link to={viewTo(r)} className="mgr-btn small">View</Link></td>}
                  {cols.map((c) => (
                    <td key={c.key} className={c.num ? "num" : c.nowrap ? "whitespace-nowrap" : ""}>{c.render ? c.render(r) : c.num ? num(r[c.key]) : r[c.key]}</td>
                  ))}
                </tr>
              ))}
              {rows && !rows.length && <tr><td colSpan={cols.length + 1} style={{ color: "#888" }}>Nothing here yet.</td></tr>}
            </tbody>
            {hasTotals && rows?.length > 0 && (
              <tfoot>
                <tr>{viewTo && <td />}{cols.map((c, i) => (
                  <td key={c.key} className={c.num ? "num" : ""}>
                    {c.total ? num(rows.reduce((s, r) => s + (typeof c.total === "function" ? c.total(r) : r[c.key] || 0), 0)) : i === 0 ? `Total${foreignNote || ""}` : ""}
                  </td>
                ))}</tr>
              </tfoot>
            )}
          </table>
        </div>
      )}
      {footer}
    </Box>
  );
}

/** Labeled form field, Manager style (bold label above the input). */
export function Field({ label, id, children }) {
  return <div><label className="mgr-label" htmlFor={id}>{label}</label>{children}</div>;
}

/** Major units typed by a person ("1,234.50") to minor units. */
export const toMinor = (v) => Math.round(Number(String(v ?? "").replace(/,/g, "")) * 100) || 0;

/** Bank and cash accounts for "Received in" / "Paid from" selects. */
export function CashSelect({ id, value, onChange, accounts, exclude }) {
  return (
    <select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">Choose an account</option>
      {(accounts || []).filter((a) => a.id !== exclude).map((a) => (
        <option key={a.id} value={a.id}>{a.name}{a.kind === "bank" ? ` (${a.currency})` : ""}</option>
      ))}
    </select>
  );
}
