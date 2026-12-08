/** Shared pieces for the Manager.io-style accounting area (P12). Styles live in manager.css under `.mgr`. */
import { createContext, useContext } from "react";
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
