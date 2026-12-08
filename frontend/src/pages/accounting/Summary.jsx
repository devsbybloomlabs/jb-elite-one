/** Summary tab: balance sheet and profit and loss cards, like Manager's Summary. Amounts drill down to the account. */
import { useState } from "react";
import { useApi } from "@/lib/useApi";
import { Box, Loading, MgrButton, SummaryCard, TotalBar, useAcct } from "./components";

export default function Summary() {
  const { companyId } = useAcct();
  const [range, setRange] = useState({ start: "", end: "" });
  const [editing, setEditing] = useState(false);
  const { data, error } = useApi(companyId ? "/accounting/summary" : null,
    { company_id: companyId, ...(range.start && { start: range.start }), ...(range.end && { end: range.end }) });
  const link = (acc) => `/accounting/accounts/${acc}?start=${data?.start}&end=${data?.end}`;
  const bsLink = (acc) => `/accounting/accounts/${acc}?end=${data?.end}`;

  return (
    <Box title="Summary" tools={<>
      <MgrButton onClick={() => setEditing((e) => !e)} data-testid="summary-edit">Edit</MgrButton>
      {data && <span style={{ color: "#888", fontSize: 12 }}>
        Balance sheet as at {data.end} · Profit and loss {data.start} to {data.end}
      </span>}
    </>}>
      {editing && <PeriodForm value={range} onApply={(v) => { setRange(v); setEditing(false); }} />}
      {!data ? <Loading error={error} /> : (
        <div className="mgr-summary">
          <div>
            <h3>Balance Sheet</h3>
            <SummaryCard label="Assets" total={data.balance_sheet.assets.total_minor}
              rows={data.balance_sheet.assets.rows} linkFor={bsLink} />
            <SummaryCard label="Liabilities" total={data.balance_sheet.liabilities.total_minor}
              rows={data.balance_sheet.liabilities.rows} linkFor={bsLink} />
            <SummaryCard label="Equity" total={data.balance_sheet.equity.total_minor}
              rows={data.balance_sheet.equity.rows} linkFor={bsLink} />
          </div>
          <div>
            <h3>Profit and Loss Statement</h3>
            <SummaryCard label="Income" total={data.profit_and_loss.income.total_minor}
              rows={data.profit_and_loss.income.rows} linkFor={link} />
            <SummaryCard label="Cost of Sales" less total={data.profit_and_loss.cost_of_sales.total_minor}
              rows={data.profit_and_loss.cost_of_sales.rows} linkFor={link} />
            <TotalBar label="Gross Profit (Loss)" minor={data.profit_and_loss.gross_profit_minor} />
            <SummaryCard label="Expenses" less total={data.profit_and_loss.expenses.total_minor}
              rows={data.profit_and_loss.expenses.rows} linkFor={link} />
            <TotalBar label="Net Profit (Loss)" minor={data.profit_and_loss.net_profit_minor} />
          </div>
        </div>
      )}
    </Box>
  );
}

function PeriodForm({ value, onApply }) {
  const [v, setV] = useState(value);
  return (
    <div className="mb-4 flex flex-wrap items-end gap-3 border-b pb-4" style={{ borderColor: "#eee" }}>
      <div>
        <label className="mgr-label" htmlFor="sum-start">From</label>
        <input id="sum-start" type="date" value={v.start} onChange={(e) => setV({ ...v, start: e.target.value })} />
      </div>
      <div>
        <label className="mgr-label" htmlFor="sum-end">To</label>
        <input id="sum-end" type="date" value={v.end} onChange={(e) => setV({ ...v, end: e.target.value })} />
      </div>
      <MgrButton primary onClick={() => onApply(v)}>Update</MgrButton>
      <MgrButton onClick={() => onApply({ start: "", end: "" })}>This financial year</MgrButton>
    </div>
  );
}
