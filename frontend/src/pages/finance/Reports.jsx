/** Reports (P12, Manager's Reports tab): one list of every finance report, each opening where it lives.
 * Settings: chart of accounts, periods and which Finance tabs this company shows (Manager's Customize). */
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Button, PageHeader, Select } from "@/components/ui";
import { useAction } from "@/components/biz";
import Ledger from "./Ledger";
import { FINANCE_NAV, Panel, useFinance } from "./kit";

const REPORTS = [
  { group: "Financial statements", items: [
    { to: "/finance/statements", name: "Profit and loss, balance sheet and cash flow", note: "Per company or consolidated in PHP, against the prior period." },
    { to: "/finance/journal-entries?view=tb", name: "Trial balance", note: "Every account's debit or credit balance on a date." },
    { to: "/finance/budget", name: "Budget against actual, and segments", note: "Spending against budget, patterns, results by product line or country." },
  ] },
  { group: "Customers and suppliers", items: [
    { to: "/finance/sales-invoices", name: "Aged receivables", note: "What customers owe, by how late it is." },
    { to: "/finance/purchase-invoices", name: "Aged payables", note: "What we owe suppliers, by due date." },
    { to: "/finance/customers", name: "Customer balances", note: "Each customer's open and overdue amount." },
  ] },
  { group: "Cash", items: [
    { to: "/finance/bank-reconciliations", name: "Bank reconciliation", note: "Statement lines against the books, and the difference left." },
    { to: "/finance/insights", name: "Cash for the next 13 weeks", note: "Money in and out by due date, with the financial analyst's notes." },
  ] },
];

/** General ledger transactions: pick an account, open its lines. */
function LedgerTransactions() {
  const { companyId } = useFinance();
  const nav = useNavigate();
  const { data } = useApi(companyId ? "/finance/accounts" : null, { company_id: companyId });
  return (
    <div className="flex flex-wrap items-end gap-3">
      <Select label="General ledger transactions for" className="w-80" value="" placeholder="Choose an account"
        options={(data?.items || []).map((a) => ({ value: a.code, label: `${a.code} ${a.name}` }))}
        onChange={(e) => e.target.value && nav(`/finance/accounts/${e.target.value}`)} />
    </div>
  );
}

export default function Reports() {
  return (
    <>
      <PageHeader title="Reports" sub="Every finance report in one place. Each opens on today's figures; change the period inside the report." />
      <div className="space-y-5">
        {REPORTS.map((g) => (
          <Panel key={g.group} title={g.group} bodyClassName="px-2 pb-3 pt-2">
            <ul>
              {g.items.map((r) => (
                <li key={r.name}>
                  <Link to={r.to} className="group flex items-center justify-between gap-4 rounded-xl px-3 py-3 transition hover:bg-white/[0.03]">
                    <span className="min-w-0">
                      <span className="block text-[15px] font-semibold text-white group-hover:text-jb-soft">{r.name}</span>
                      <span className="block text-[13px] text-white/55">{r.note}</span>
                    </span>
                    <ChevronRight size={16} className="shrink-0 text-white/30" />
                  </Link>
                </li>
              ))}
            </ul>
          </Panel>
        ))}
        <Panel title="General ledger"><LedgerTransactions /></Panel>
      </div>
    </>
  );
}

/** Which Finance tabs this company shows. Summary, Reports and Settings always show. */
function TabsChoice() {
  const { companyId, company, counts, reloadCounts } = useFinance();
  const { can } = useAuth();
  const [on, setOn] = useState(new Set());
  const [run, busy] = useAction();
  const keyed = FINANCE_NAV.flatMap((g) => g.items).filter((i) => i.key && counts[i.key] && !i.soon);
  useEffect(() => { setOn(new Set(Object.values(counts).filter((t) => t.enabled).map((t) => t.key))); }, [counts]);
  const editable = can("finance", "approve") && can("finance", "edit");
  const save = async () => {
    if (await run("tabs", () => api.put("/accounting/tabs", { company_id: companyId, tabs: [...on] }), "Finance tabs updated")) reloadCounts();
  };
  return (
    <Panel title="Tabs" className="mb-6" aside={<span className="text-sm text-white/50">For {company?.label}</span>}>
      <p className="mb-3 text-sm text-white/60">Hide what {company?.label || "this company"} doesn't use. {!editable && "Only finance managers can change this."}</p>
      <div className="grid gap-x-6 gap-y-2 sm:grid-cols-2 lg:grid-cols-3">
        {keyed.map((i) => {
          const locked = counts[i.key]?.locked;
          return (
            <label key={i.key} className="flex items-center gap-2.5 text-sm text-white/85">
              <input type="checkbox" className="h-4 w-4 accent-[#1F99DD]" checked={on.has(i.key) || locked} disabled={locked || !editable}
                onChange={(e) => setOn((s) => { const n = new Set(s); e.target.checked ? n.add(i.key) : n.delete(i.key); return n; })} />
              {i.label}
            </label>
          );
        })}
      </div>
      {editable && <Button className="mt-4" busy={busy === "tabs"} onClick={save}>Save</Button>}
    </Panel>
  );
}

export function Settings() {
  return (
    <Ledger title="Settings" sub="The chart of accounts, closed periods, and which Finance tabs this company shows." views={["coa", "periods"]}>
      <TabsChoice />
    </Ledger>
  );
}
