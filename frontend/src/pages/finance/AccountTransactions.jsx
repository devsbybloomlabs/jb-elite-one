/** Account transactions (Summary drill-down, General ledger transactions): every ledger line on one account with its
 * running balance, each linked to the document that made it. */
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Alert, PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { useApi } from "@/lib/useApi";
import { amt, useFinance } from "./kit";
import { fmtDay } from "../dayText";

const SOURCE_LABEL = {
  invoice: "Sales invoice", receipt: "Receipt", supplier_invoice: "Purchase invoice", ap_payment: "Payment",
  manual: "Journal entry", reversal: "Reversal", bank: "Bank", payroll_run: "Payroll", expense_claim: "Expense claim",
  goods_receipt: "Goods receipt", delivery: "Delivery", opening: "Starting balance", commission_run: "Commissions",
  cash_advance: "Cash advance", petty_cash_fund: "Petty cash", intercompany: "Intercompany", transfer: "Transfer",
  credit_note: "Credit note", debit_note: "Debit note", depreciation: "Depreciation",
};

/** Where a ledger line's source document lives in the app. */
export function sourceLink(src) {
  if (!src?.id) return null;
  return {
    invoice: `/finance/sales-invoices/${src.id}`, supplier_invoice: `/finance/purchase-invoices/${src.id}`,
    receipt: `/finance/receipts/${src.id}`, expense_claim: `/expenses/claims/${src.id}`, payroll_run: `/hr/payroll/${src.id}`,
  }[src.type] || null;
}

export default function AccountTransactions() {
  const { code } = useParams();
  const [sp] = useSearchParams();
  const { companyId } = useFinance();
  const { data: d, error, loading } = useApi(companyId ? `/accounting/accounts/${code}/transactions` : null, {
    company_id: companyId, ...(sp.get("start") && { start: sp.get("start") }), ...(sp.get("end") && { end: sp.get("end") }) });
  const rows = d ? [
    ...(d.start ? [{ id: "opening", date: d.start, memo: "Starting balance", balance_minor: d.opening_minor, opening: true }] : []),
    ...d.items.map((t, i) => ({ ...t, id: `${t.entry_id}-${i}` })),
  ] : null;
  return (
    <>
      <PageHeader title={d ? `${d.account} ${d.name}` : "Account"}
        sub={d && `${d.start ? `${fmtDay(d.start)} to ${fmtDay(d.end)}` : `Everything to ${fmtDay(d.end)}`}, ${d.currency}. Closing balance ${amt(d.closing_minor)}.`}
        actions={<Link to="/finance" className="text-sm text-white/60 hover:text-white">Back to Summary</Link>} />
      {error && <Alert>{error}</Alert>}
      {d?.truncated && <Alert kind="warning">Showing the first 5,000 lines. Narrow the dates.</Alert>}
      <DataTable rows={rows} loading={loading} empty="No transactions in this period."
        totals={d && { balance: amt(d.closing_minor) }} totalsLabel="Closing balance"
        columns={[
          { key: "date", label: "Date", className: "whitespace-nowrap", render: (t) => fmtDay(t.date) },
          { key: "number", label: "Entry", className: "whitespace-nowrap", render: (t) => t.number || "" },
          { key: "source", label: "From", className: "whitespace-nowrap", render: (t) => {
            if (t.opening) return "";
            const label = `${SOURCE_LABEL[t.source?.type] || t.source?.type || ""}${t.source?.number ? ` ${t.source.number}` : ""}`;
            const to = sourceLink(t.source);
            return to ? <Link to={to} className="text-jb-soft hover:underline">{label}</Link> : label;
          } },
          { key: "memo", label: "Description", render: (t) => <span className={t.opening ? "text-white/55" : ""}>{t.memo}</span> },
          { key: "debit", label: "Debit", className: "whitespace-nowrap text-right tabular-nums", render: (t) => (t.debit_minor ? amt(t.debit_minor) : "") },
          { key: "credit", label: "Credit", className: "whitespace-nowrap text-right tabular-nums", render: (t) => (t.credit_minor ? amt(t.credit_minor) : "") },
          { key: "balance", label: "Balance", className: "whitespace-nowrap text-right tabular-nums", render: (t) => amt(t.balance_minor) },
        ]} />
    </>
  );
}
