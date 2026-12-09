import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { Alert, Input, PageHeader, Select } from "@/components/ui";
import { cn } from "@/lib/utils";
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";
import { CompanyPicker, Row, periodOptions, today, whole } from "./common";
import { fmtDay } from "../dayText";
import { useFinance } from "./kit";

const CUR_COL = "inline-block w-32 text-right";
const PRIOR_COL = "ml-4 hidden w-28 text-right text-white/45 sm:inline-block";

const KINDS = [["pnl", "Profit and loss"], ["balance-sheet", "Balance sheet"], ["cash-flow", "Cash flow"]];

function Section({ title, rows, cur, compare }) {
  if (!rows?.length) return null;
  return (
    <div className="mb-2">
      <p className="pt-3 text-sm font-semibold text-white/70">{title}</p>
      {rows.map((r) => (
        <Row key={r.account} indent name={`${r.account} ${r.name}`}
          amount={compare ? <><span className={CUR_COL}>{whole(r.amount_minor, cur)}</span><span className={PRIOR_COL}>{whole(compare[r.account] || 0, cur)}</span></> : whole(r.amount_minor, cur)} />
      ))}
    </div>
  );
}

function Pnl({ d }) {
  const c = d.current;
  const cur = d.currency;
  const prior = Object.fromEntries([...d.prior.income, ...d.prior.cost_of_sales, ...d.prior.expenses].map((r) => [r.account, r.amount_minor]));
  const both = (a, b) => <><span className={CUR_COL}>{whole(a, cur)}</span><span className={PRIOR_COL}>{whole(b, cur)}</span></>;
  // accounts that only moved in the prior period still get a row
  const withPrior = (curRows, priorRows) => [...curRows, ...priorRows.filter((p) => !curRows.some((r) => r.account === p.account)).map((p) => ({ ...p, amount_minor: 0 }))]
    .sort((a, b) => a.account.localeCompare(b.account));
  const lastDay = new Date(new Date(d.end).getTime() - 86400000).toISOString().slice(0, 10);
  return (
    <>
      <div className="mb-2 flex items-baseline justify-between gap-2 text-xs text-white/50"><span>{fmtDay(d.start)} to {fmtDay(lastDay)}</span><span><span className={CUR_COL}>This period</span><span className={PRIOR_COL}>Prior period</span></span></div>
      <Section title="Income" rows={withPrior(c.income, d.prior.income)} cur={cur} compare={prior} />
      <Row strong name="Total income" amount={both(c.total_income_minor, d.prior.total_income_minor)} />
      <Section title="Cost of sales" rows={withPrior(c.cost_of_sales, d.prior.cost_of_sales)} cur={cur} compare={prior} />
      <Row strong name="Gross profit" amount={both(c.gross_profit_minor, d.prior.gross_profit_minor)} />
      <Section title="Operating expenses" rows={withPrior(c.expenses, d.prior.expenses)} cur={cur} compare={prior} />
      <Row strong name="Total expenses" amount={both(c.total_expenses_minor, d.prior.total_expenses_minor)} />
      <div className={cn("mt-4 flex items-baseline justify-between rounded-xl px-3 py-3", c.net_income_minor >= 0 ? "bg-jb/15" : "bg-red-500/15")}>
        <span className="text-base font-semibold">Net income</span>
        <span className="text-right"><span className="block text-2xl font-bold tabular-nums">{whole(c.net_income_minor, cur)}</span>
          <span className="text-xs text-white/55">Prior period {whole(d.prior.net_income_minor, cur)}</span></span>
      </div>
      {d.rates && (
        <p className="mt-4 text-xs text-white/50">Translated at average BSP rates: {Object.entries(d.rates).map(([k, v]) => `${k} ${v}`).join(", ")}.
          Intercompany income and expenses eliminated (net {whole(c.eliminated_intercompany_net_minor, cur)}).</p>
      )}
    </>
  );
}

function BalanceSheet({ d }) {
  const cur = d.currency;
  return (
    <>
      <p className={cn("mb-3 text-sm", d.balanced ? "text-emerald-300" : "text-red-300")}>{d.balanced ? "Assets equal liabilities plus equity." : "Does not balance."} As of {fmtDay(d.as_of)}.</p>
      <div className="grid gap-8 lg:grid-cols-2">
        <div>
          <Section title="Assets" rows={d.assets} cur={cur} />
          <Row strong name="Total assets" amount={whole(d.total_assets_minor, cur)} />
        </div>
        <div>
          <Section title="Liabilities" rows={d.liabilities} cur={cur} />
          <Row strong name="Total liabilities" amount={whole(d.total_liabilities_minor, cur)} />
          <Section title="Equity" rows={d.equity} cur={cur} />
          <Row indent name="Earnings to date" amount={whole(d.earnings_minor, cur)} />
          {d.company_id === "consolidated" && <Row indent name="Translation reserve" amount={whole(d.translation_reserve_minor, cur)} />}
          {d.company_id === "consolidated" && d.intercompany_difference_minor !== 0 && <Row indent name="Intercompany difference" amount={whole(d.intercompany_difference_minor, cur)} />}
          <Row strong name="Total equity" amount={whole(d.total_equity_minor, cur)} />
          <Row strong name="Liabilities and equity" amount={whole(d.total_liabilities_minor + d.total_equity_minor, cur)} />
        </div>
      </div>
      {d.rates && (
        <p className="mt-4 text-xs text-white/50">Balances at closing BSP rates, earnings at average rates since the books began: {Object.entries(d.rates).map(([k, v]) => `${k} ${v.closing} closing, ${v.average} average`).join("; ")}. Intercompany profit is eliminated from earnings.
          Intercompany receivable {whole(d.eliminated_intercompany.receivable_minor, cur)} and payable {whole(d.eliminated_intercompany.payable_minor, cur)} eliminated.</p>
      )}
    </>
  );
}

function CashFlow({ d }) {
  const cur = d.currency;
  return (
    <>
      <Row name="Cash at start" amount={whole(d.cash_open_minor, cur)} muted />
      <p className="pt-3 text-sm font-semibold text-white/70">Operating</p>
      <Row indent name="Net income" amount={whole(d.net_income_minor, cur)} />
      {d.operating.map((r) => <Row key={r.account} indent name={`Change in ${r.name}`} amount={whole(r.amount_minor, cur)} />)}
      <Row strong name="Cash from operations" amount={whole(d.net_operating_minor, cur)} />
      <Section title="Investing" rows={d.investing} cur={cur} />
      <Row strong name="Cash from investing" amount={whole(d.net_investing_minor, cur)} />
      <Section title="Financing" rows={d.financing} cur={cur} />
      <Row strong name="Cash from financing" amount={whole(d.net_financing_minor, cur)} />
      {d.fx_effect_minor != null && <Row name="Exchange rate effect on cash" amount={whole(d.fx_effect_minor, cur)} />}
      <div className="mt-4 flex items-baseline justify-between rounded-xl bg-jb/15 px-3 py-3">
        <span className="text-base font-semibold">Cash at end</span>
        <span className="text-2xl font-bold tabular-nums">{whole(d.cash_close_minor, cur)}</span>
      </div>
      <p className="mt-3 text-xs text-white/50">Indirect method. {d.reconciles ? "Ties to the cash accounts in the ledger." : "Doesn't tie to the cash accounts: check unclassified accounts."}</p>
    </>
  );
}

export default function Statements() {
  // P21 D: Command Deck's revenue, gross profit and cash open the statement they come from with ?kind=, ?company=
  // (a business or "consolidated"), ?period= (2026-12, 2026-Q4, 2026) and ?as_of=
  const [sp] = useSearchParams();
  const linkedCo = sp.get("company");
  const [kind, setKind] = useState(KINDS.some(([k]) => k === sp.get("kind")) ? sp.get("kind") : "pnl");
  // FIN-13: open on the business picked in Treasury (and follow it); Consolidated stays one pick away
  const { companyId, companies } = useFinance();
  const [company, setCompany] = useState(linkedCo || companyId || "consolidated");
  // a linked company wins; the picker on this page still changes it
  useEffect(() => { if (companyId && !linkedCo) setCompany(companyId); }, [companyId, linkedCo]);
  const coName = (id) => (id === "consolidated" ? "JB Elite group" : companies?.find((c) => c.value === id)?.label || id);
  const linkedPeriod = /^\d{4}(-(\d{2}|Q[1-4]))?$/.test(sp.get("period") || "") ? sp.get("period") : null;
  const base = periodOptions();
  const opts = linkedPeriod && !base.some((o) => o.value === linkedPeriod) ? [...base, { value: linkedPeriod, label: fmtDay(linkedPeriod) }] : base;
  const [period, setPeriod] = useState(linkedPeriod || opts[3].value);
  const [asOf, setAsOf] = useState(/^\d{4}-\d{2}-\d{2}$/.test(sp.get("as_of") || "") ? sp.get("as_of") : today());
  const params = kind === "balance-sheet" ? { company_id: company, as_of: asOf } : { company_id: company, period };
  const { data, error, loading } = useApi(`/finance/statements/${kind}`, params);
  return (
    <>
      <PageHeader title="Financial statements" sub="Built straight from the ledger. Consolidated figures are in PHP at BSP rates." />
      <div className="mb-5 flex flex-wrap items-end gap-3">
        <TabRow as="div" plain role="tablist" aria-label="Statement" className="flex-wrap">
          {KINDS.map(([k, l]) => (
            <button key={k} type="button" role="tab" aria-selected={kind === k} onClick={() => setKind(k)}
              className={tabClass(kind === k)}>{l}</button>
          ))}
        </TabRow>
        <CompanyPicker group value={company} onChange={setCompany} />
        {kind === "balance-sheet"
          ? <Input label="As of" type="date" className="w-44" max={today()} value={asOf} onChange={(e) => setAsOf(e.target.value)} />
          : <Select label="Period" className="w-44" value={period} onChange={(e) => setPeriod(e.target.value)} options={opts} />}
      </div>
      {error && <Alert>{error}</Alert>}
      <section className="card max-w-4xl p-6" aria-busy={loading}>
        <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-xl font-semibold">{KINDS.find(([k]) => k === kind)[1]}</h2>
          {data && <p className="text-sm text-white/55">{coName(data.company_id)} · {data.currency}{data.period ? ` · ${fmtDay(data.period)}` : ""}</p>}
        </div>
        {data && kind === "pnl" && data.current && <Pnl d={data} />}
        {data && kind === "balance-sheet" && data.assets && <BalanceSheet d={data} />}
        {data && kind === "cash-flow" && data.operating && <CashFlow d={data} />}
      </section>
    </>
  );
}
