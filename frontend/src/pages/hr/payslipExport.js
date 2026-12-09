/** Payslip to paper or file: a print sheet (the browser's Save as PDF works from it) and a CSV download. Plain
 *  light styling so it prints the same in either theme. */
import { fmtMoney } from "@/lib/format";

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const GROUPS = [["earning", "Earnings"], ["deduction", "Deductions"], ["employer", "Paid by the company (not deducted)"]];
const day = (iso) => (iso ? new Date(`${String(iso).slice(0, 10)}T00:00:00`).toLocaleDateString("en-PH", { year: "numeric", month: "short", day: "numeric" }) : "-");

export const payslipName = (slip) => `payslip-${(slip.employee?.employee_no || "me").toLowerCase()}-${slip.period || "period"}${slip.cycle ? `-c${slip.cycle}` : ""}`;

function sheet(slip) {
  const cur = slip.currency || "PHP";
  const rows = GROUPS.map(([type, title]) => {
    const ls = (slip.lines || []).filter((l) => l.type === type);
    if (!ls.length) return "";
    return `<h2>${esc(title)}</h2><table>${ls.map((l) => `<tr><td>${esc(l.label)}</td><td class="n">${esc(fmtMoney(l.amount_minor, cur))}</td></tr>`).join("")}</table>`;
  }).join("");
  return `<!doctype html><html><head><meta charset="utf-8"><title>${esc(payslipName(slip))}</title><style>
    body{font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#111;margin:40px auto;max-width:640px;padding:0 16px}
    h1{font-size:20px;margin:0}h2{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#666;margin:22px 0 4px}
    p{margin:2px 0;color:#555}table{width:100%;border-collapse:collapse}td{padding:5px 0;border-bottom:1px solid #eee}.n{text-align:right;font-variant-numeric:tabular-nums}
    .net{margin-top:22px;padding:14px 16px;background:#f3f6f9;border-radius:10px}.net b{font-size:26px;display:block}
  </style></head><body>
    <h1>Payslip</h1><p><b>${esc(slip.employee?.name)}</b> &middot; ${esc(slip.employee?.employee_no)} &middot; ${esc(slip.department)}</p>
    <p>${esc(day(slip.start))} to ${esc(day(slip.end))} &middot; paid ${esc(day(slip.paid_on || slip.pay_date))}</p>
    <div class="net"><b>${esc(fmtMoney(slip.net_minor, cur))}</b>Net pay</div>${rows}
  </body></html>`;
}

/** Prints through a hidden frame so no pop-up blocker gets in the way (phones included). */
export function printPayslip(slip) {
  const f = document.createElement("iframe");
  f.setAttribute("aria-hidden", "true");
  f.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0";
  document.body.appendChild(f);
  f.srcdoc = sheet(slip);
  f.onload = () => {
    try { f.contentWindow.focus(); f.contentWindow.print(); } finally { setTimeout(() => f.remove(), 60000); }
  };
}

export function downloadPayslipCsv(slip) {
  const cur = slip.currency || "PHP";
  const q = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = [["Section", "Item", "Amount"].map(q).join(",")];
  GROUPS.forEach(([type, title]) => (slip.lines || []).filter((l) => l.type === type)
    .forEach((l) => lines.push([title, l.label, (l.amount_minor / 100).toFixed(2)].map(q).join(","))));
  lines.push(["Net pay", cur, (slip.net_minor / 100).toFixed(2)].map(q).join(","));
  const url = URL.createObjectURL(new Blob([lines.join("\r\n")], { type: "text/csv;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: `${payslipName(slip)}.csv` });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
