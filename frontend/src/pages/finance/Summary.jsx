/** Finance Summary (P12, Manager's Summary tab): headline figures, then the balance sheet and profit and loss by
 * group. Every amount opens the account's transactions. */
import { useState } from "react";
import { Link } from "react-router-dom";
import { CalendarRange } from "lucide-react";
import { Alert, Button, Input, PageHeader } from "@/components/ui";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";
import { useApi } from "@/lib/useApi";
import { fmtCompact } from "@/lib/format";
import { amt, useFinance } from "./kit";
import { fmtDay } from "../dayText";

const sumOf = (rows, pred) => rows.filter(pred).reduce((s, r) => s + r.amount_minor, 0);

function Figures({ d }) {
  const assets = d.balance_sheet.assets.rows;
  const liab = d.balance_sheet.liabilities.rows;
  const cur = d.currency;
  const list = [
    { n: sumOf(assets, (r) => /^10/.test(r.account)), label: "Cash in bank and on hand", to: "/finance/bank-accounts" },
    { n: sumOf(assets, (r) => r.account === "1100"), label: "Owed to us by customers", to: "/finance/sales-invoices" },
    { n: sumOf(liab, (r) => r.account === "2000"), label: "We owe suppliers", to: "/finance/purchase-invoices" },
    { n: d.profit_and_loss.net_profit_minor, label: `Net profit since ${fmtDay(d.start)}`, to: "/finance/statements" },
  ];
  return (
    <ul className="grid grid-cols-2 gap-x-8 gap-y-6 md:grid-cols-4">
      {list.map((t) => (
        <li key={t.label}>
          <Link to={t.to} title={amt(t.n)} className="group block rounded-xl transition active:scale-[0.98]">
            <span className="block text-[40px] font-bold leading-none tracking-tight tabular-nums text-white transition-colors group-hover:text-jb-soft">
              {/* FIN-20: the currency code goes first, as everywhere else ("PHP 64.6M"), smaller so the figure leads */}
              <span className="mr-1.5 align-baseline text-[0.45em] font-semibold tracking-normal text-white/55">{cur}</span>{fmtCompact(t.n, cur).replace(`${cur} `, "")}
            </span>
            <span className="mt-2 block text-[14px] leading-snug text-white/65">{t.label}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** One group (Assets, Income, ...): name and total on a tone step, then a row per account. */
function Group({ label, less, group, linkFor }) {
  return (
    <section aria-label={label} className="overflow-hidden rounded-[20px] bg-ink-800">
      <div className="flex items-baseline justify-between gap-4 bg-white/[0.03] px-5 py-4">
        <h3 className="text-[17px] font-semibold text-white">{label}{less && <span className="ml-2 text-xs font-normal text-white/50">deducted</span>}</h3>
        <span className="text-[17px] font-semibold tabular-nums text-white">{amt(group.total_minor)}</span>
      </div>
      {group.rows.length > 0 && (
        <ul className="px-5 py-3">
          {group.rows.map((r) => (
            <li key={r.account || r.name} className="flex items-baseline justify-between gap-4 py-1.5 text-[14px]">
              <span className="min-w-0 text-white/75">{r.name}</span>
              {r.account
                ? <Link to={linkFor(r.account)} className="shrink-0 tabular-nums text-jb-soft hover:underline">{amt(r.amount_minor)}</Link>
                : <span className="shrink-0 tabular-nums text-white/75">{amt(r.amount_minor)}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Total({ label, minor, accent }) {
  return (
    <div className={`flex items-baseline justify-between gap-4 rounded-[20px] px-5 py-4 ${accent ? "bg-jb/10" : "bg-ink-800"}`}>
      <span className={`text-[17px] font-semibold ${accent ? "text-jb-soft" : "text-white"}`}>{label}</span>
      <span className={`text-[17px] font-bold tabular-nums ${accent ? "text-jb-soft" : "text-white"}`}>{amt(minor)}</span>
    </div>
  );
}

function Period({ value, onApply }) {
  const [open, setOpen] = useState(false);
  const [v, setV] = useState(value);
  return (
    <Popover open={open} onOpenChange={(o) => { setOpen(o); if (o) setV(value); }}>
      <PopoverTrigger asChild>
        <Button variant="ghost"><CalendarRange size={15} /> Period</Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-72 space-y-3 border-white/10 bg-ink-800 text-white">
        <Input label="From" type="date" value={v.start} onChange={(e) => setV({ ...v, start: e.target.value })} />
        <Input label="To" type="date" value={v.end} onChange={(e) => setV({ ...v, end: e.target.value })} />
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => { onApply(v); setOpen(false); }}>Apply</Button>
          <Button variant="ghost" onClick={() => { onApply({ start: "", end: "" }); setOpen(false); }}>This financial year</Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}

/** What needs doing, from the finance overview: each links to the list it is about. */
function Todo() {
  const { data } = useApi("/finance/overview");
  const t = data?.todo;
  if (!t) return null;
  const n = (c, one, many) => `${c} ${c === 1 ? one : many}`;
  const items = [
    t.draft_invoices > 0 && { to: "/finance/sales-invoices?status=draft", label: `${n(t.draft_invoices, "invoice", "invoices")} to issue` },
    t.unmatched_bank_lines > 0 && { to: "/finance/bank-reconciliations", label: `${n(t.unmatched_bank_lines, "bank line", "bank lines")} to match` },
    t.payments_awaiting_approval > 0 && { to: "/approvals", label: `${n(t.payments_awaiting_approval, "payment", "payments")} awaiting approval` },
    t.journals_awaiting_approval > 0 && { to: "/approvals", label: `${n(t.journals_awaiting_approval, "journal", "journals")} awaiting approval` },
  ].filter(Boolean);
  if (!items.length) return null;
  return (
    <div className="flex flex-wrap gap-2 text-sm">
      {items.map((i) => <Link key={i.label} to={i.to} className="rounded-xl bg-white/5 px-3 py-2 text-white/85 transition hover:bg-white/10 active:scale-[0.97]">{i.label}</Link>)}
    </div>
  );
}

export default function Summary() {
  const { companyId, company } = useFinance();
  const [range, setRange] = useState({ start: "", end: "" });
  const { data: d, error } = useApi(companyId ? "/accounting/summary" : null,
    { company_id: companyId, ...(range.start && { start: range.start }), ...(range.end && { end: range.end }) });
  const pl = (acc) => `/finance/accounts/${acc}?start=${d.start}&end=${d.end}`;
  const bs = (acc) => `/finance/accounts/${acc}?end=${d.end}`;
  return (
    <>
      <PageHeader title="Summary"
        sub={d ? `${company?.label || ""}, ${d.currency}. Balance sheet at ${fmtDay(d.end)}; profit and loss from ${fmtDay(d.start)}.` : company?.label}
        actions={<Period value={range} onApply={setRange} />} />
      {error && <Alert>{error}</Alert>}
      {d && (
        <div className="space-y-8">
          <Figures d={d} />
          <Todo />
          <div className="grid gap-5 xl:grid-cols-2">
            <div className="space-y-3">
              <h2 className="text-[17px] font-semibold text-white/55">Balance sheet</h2>
              <Group label="Assets" group={d.balance_sheet.assets} linkFor={bs} />
              <Group label="Liabilities" less group={d.balance_sheet.liabilities} linkFor={bs} />
              <Total label="Net assets" minor={d.balance_sheet.net_assets_minor} />
              <Group label="Equity" group={d.balance_sheet.equity} linkFor={bs} />
            </div>
            <div className="space-y-3">
              <h2 className="text-[17px] font-semibold text-white/55">Profit and loss</h2>
              <Group label="Income" group={d.profit_and_loss.income} linkFor={pl} />
              <Group label="Cost of sales" less group={d.profit_and_loss.cost_of_sales} linkFor={pl} />
              <Total label="Gross profit" minor={d.profit_and_loss.gross_profit_minor} />
              <Group label="Expenses" less group={d.profit_and_loss.expenses} linkFor={pl} />
              <Total label="Net profit" minor={d.profit_and_loss.net_profit_minor} accent />
            </div>
          </div>
        </div>
      )}
    </>
  );
}
