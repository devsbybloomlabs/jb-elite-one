/** Drill-down from a Summary amount: every ledger line on one account, with the running balance. */
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { Box, Loading, MgrButton, num, useAcct } from "./components";

const SOURCE_LABEL = {
  invoice: "Sales invoice", receipt: "Receipt", supplier_invoice: "Purchase invoice", ap_payment: "Payment",
  manual: "Journal entry", reversal: "Reversal", bank: "Bank", payroll_run: "Payroll", expense_claim: "Expense claim",
  goods_receipt: "Goods receipt", delivery: "Delivery", opening: "Starting balance", commission_run: "Commissions",
  cash_advance: "Cash advance", petty_cash_fund: "Petty cash", intercompany: "Intercompany", transfer: "Transfer",
  credit_note: "Credit note", debit_note: "Debit note", depreciation: "Depreciation",
};

/** Where a ledger line's source document lives. */
export function sourceLink(src) {
  if (!src?.id) return null;
  switch (src.type) {
    case "invoice": return `/finance/receivables/${src.id}`;
    case "supplier_invoice": return `/finance/payables/${src.id}`;
    case "expense_claim": return `/expenses/claims/${src.id}`;
    case "payroll_run": return `/hr/payroll/${src.id}`;
    default: return null;
  }
}

export default function AccountTransactions() {
  const { code } = useParams();
  const [sp] = useSearchParams();
  const { companyId } = useAcct();
  const params = { company_id: companyId, ...(sp.get("start") && { start: sp.get("start") }),
    ...(sp.get("end") && { end: sp.get("end") }) };
  const { data, error } = useApi(companyId ? `/accounting/accounts/${code}/transactions` : null, params);

  return (
    <Box title={data ? `${data.account} ${data.name}` : "Account"} tools={<MgrButton to="/accounting">Back to Summary</MgrButton>}>
      {!data ? <Loading error={error} /> : (
        <>
          <p className="mb-3" style={{ color: "#666" }}>
            {data.start ? `${data.start} to ${data.end}` : `All transactions to ${data.end}`} · {data.currency}
          </p>
          <div className="overflow-x-auto">
            <table className="mgr-table" data-testid="account-transactions">
              <thead>
                <tr><th>Date</th><th>Entry</th><th>Transaction</th><th>Description</th>
                  <th className="num">Debit</th><th className="num">Credit</th><th className="num">Balance</th></tr>
              </thead>
              <tbody>
                {data.start && (
                  <tr><td>{data.start}</td><td /><td /><td><em>Starting balance</em></td><td /><td />
                    <td className="num">{num(data.opening_minor)}</td></tr>
                )}
                {data.items.map((t, i) => {
                  const to = sourceLink(t.source);
                  const label = `${SOURCE_LABEL[t.source?.type] || t.source?.type || ""}${t.source?.number ? ` ${t.source.number}` : ""}`;
                  return (
                    <tr key={`${t.entry_id}-${i}`}>
                      <td className="whitespace-nowrap">{t.date}</td>
                      <td className="whitespace-nowrap">{t.number}</td>
                      <td>{to ? <Link to={to}>{label}</Link> : label}</td>
                      <td>{t.memo}</td>
                      <td className="num">{t.debit_minor ? num(t.debit_minor) : ""}</td>
                      <td className="num">{t.credit_minor ? num(t.credit_minor) : ""}</td>
                      <td className="num">{num(t.balance_minor)}</td>
                    </tr>
                  );
                })}
                {!data.items.length && <tr><td colSpan={7} style={{ color: "#888" }}>No transactions in this period.</td></tr>}
              </tbody>
              <tfoot>
                <tr><td colSpan={6}>Closing balance</td><td className="num">{num(data.closing_minor)}</td></tr>
              </tfoot>
            </table>
          </div>
          {data.truncated && <p className="mt-2" style={{ color: "#a12a22" }}>Showing the first 5,000 lines. Narrow the dates.</p>}
        </>
      )}
    </Box>
  );
}
