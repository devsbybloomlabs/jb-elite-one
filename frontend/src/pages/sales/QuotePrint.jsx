/**
 * SALES-4 (P21 F): the quotation as the white page it prints as, following the invoice pattern (finance/document.css:
 * printing shows only the .paper). The server PDF (GET /quotations/{id}/pdf) carries the same content.
 */
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, FileDown, Printer } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Alert, Button, PageHeader } from "@/components/ui";
import { PaperSheet } from "../finance/kit";
import { fmtDate } from "@/lib/format";
import "../finance/document.css";

const nf = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const amt = (minor) => nf.format(Number(minor || 0) / 100);
const lead = (days) => (days ? `About ${days} days` : "Ex-stock");
const SENT = ["sent", "accepted"];

/** Download the server-rendered PDF with the file name the server gives it. */
export function useQuotePdf(id) {
  const [busy, setBusy] = useState(false);
  const download = async () => {
    setBusy(true);
    try {
      const r = await api.get(`/quotations/${id}/pdf`, { responseType: "blob" });
      const name = /filename="([^"]+)"/.exec(r.headers?.["content-disposition"] || "")?.[1] || "quotation.pdf";
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (e) {
      toast.error(errorText(e, "The PDF couldn't be made. Try again."));
    } finally {
      setBusy(false);
    }
  };
  return [download, busy];
}

export function QuotePaper({ q }) {
  const d = q.document;
  const { company: co, customer: cu, terms: t, totals: tot } = d;
  const sent = SENT.includes(q.status);
  const disc = q.lines.some((l) => l.discount_pct);
  const span = disc ? 5 : 4;
  const vatLabel = t.vat_note ? `VAT (${t.vat_note.toLowerCase()})` : `VAT ${t.vat_rate_pct}%${t.vat_inclusive ? " (included)" : ""}`;
  const contact = [co.phone, co.email, co.website].filter(Boolean).join(" | ");
  return (
    <PaperSheet label="Quotation document">
      <header className="flex flex-wrap justify-between gap-6 border-t-4 border-[#1F99DD] pt-6">
        <div className="flex gap-4">
          <img src="/jb-logo.png" alt="JB Elite" className="h-16 w-16 shrink-0" />
          <div>
            <p className="text-lg font-bold text-neutral-900">{co.name}</p>
            {co.address && <p className="text-[13px] text-neutral-500">{co.address}</p>}
            {contact && <p className="text-[13px] text-neutral-500">{contact}</p>}
            {co.tin && <p className="text-[13px] text-neutral-500">TIN {co.tin}</p>}
          </div>
        </div>
        <div className="text-right">
          <p className="text-[26px] font-bold tracking-tight text-neutral-900">{sent ? "Quotation" : "Quotation (draft)"}</p>
          <dl className="mt-2 grid grid-cols-[auto_auto] justify-end gap-x-6 gap-y-1">
            <dt className="text-neutral-500">Quotation no.</dt><dd className="whitespace-nowrap font-semibold">{q.number}</dd>
            <dt className="text-neutral-500">Date</dt><dd className="whitespace-nowrap">{fmtDate((sent && q.sent_at) || q.created_at)}</dd>
            <dt className="text-neutral-500">Valid</dt><dd className="whitespace-nowrap">{d.validity}</dd>
            {q.created_by?.name && <><dt className="text-neutral-500">Prepared by</dt><dd className="whitespace-nowrap">{q.created_by.name}</dd></>}
          </dl>
        </div>
      </header>

      <div className="mt-8 grid gap-6 sm:grid-cols-[3fr_2fr]">
        <div>
          <p className="text-[12px] uppercase tracking-wide text-neutral-500">Quotation for</p>
          <p className="font-semibold text-neutral-900">{cu.name}</p>
          {cu.address && <p className="text-[13px] text-neutral-500">{cu.address}</p>}
          <p className="text-[13px] text-neutral-500">Customer code {cu.code}</p>
          {q.contact?.name && <p className="mt-2"><span className="text-neutral-500">Attention: </span>{q.contact.name}{q.contact.email ? ` <${q.contact.email}>` : ""}</p>}
        </div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 self-start">
          <dt className="text-neutral-500">Currency</dt><dd>{q.currency}</dd>
          <dt className="text-neutral-500">Delivery</dt><dd>{lead(q.lead_time_days)}</dd>
          <dt className="text-neutral-500">Payment</dt><dd>{t.payment_terms}</dd>
        </dl>
      </div>

      <div className="mt-8 overflow-x-auto">
        <table className="w-full min-w-[480px] text-left">
          <thead className="text-[13px] text-neutral-500">
            <tr><th className="pb-2 font-semibold">Item</th><th className="pb-2 text-right font-semibold">Qty</th>
              <th className="pb-2 text-right font-semibold">Unit price</th>{disc && <th className="pb-2 text-right font-semibold">Disc.</th>}
              <th className="pb-2 pl-4 font-semibold">Delivery</th><th className="pb-2 text-right font-semibold">Amount</th></tr>
          </thead>
          <tbody className="tabular-nums">
            {q.lines.map((l) => (
              <tr key={l.sku} className="align-top" data-testid="quote-print-line">
                <td className="py-2 pr-4"><span className="font-medium text-neutral-900">{l.description || l.sku}</span><br /><span className="text-[12px] text-neutral-500">{l.sku}</span></td>
                <td className="py-2 text-right">{l.qty}</td>
                <td className="py-2 text-right">{amt(l.unit_price_minor)}</td>
                {disc && <td className="py-2 text-right">{l.discount_pct ? `${l.discount_pct}%` : ""}</td>}
                <td className="py-2 pl-4 text-[13px] text-neutral-500">{lead(l.lead_time_days)}</td>
                <td className="py-2 text-right">{amt(l.line_total_minor)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot className="tabular-nums">
            {tot.discount_minor > 0 && <>
              <tr><td colSpan={span} className="pt-5 text-right text-neutral-500">List price total</td><td className="pt-5 text-right">{amt(tot.list_total_minor)}</td></tr>
              <tr><td colSpan={span} className="py-1 text-right text-neutral-500">Discount</td><td className="py-1 text-right">({amt(tot.discount_minor)})</td></tr>
            </>}
            <tr><td colSpan={span} className={`${tot.discount_minor > 0 ? "py-1" : "pt-5"} text-right text-neutral-500`}>Subtotal before VAT</td><td className={`${tot.discount_minor > 0 ? "py-1" : "pt-5"} text-right`}>{amt(tot.subtotal_minor)}</td></tr>
            <tr><td colSpan={span} className="py-1 text-right text-neutral-500">{vatLabel}</td><td className="py-1 text-right">{amt(tot.vat_minor)}</td></tr>
            <tr className="text-[16px] font-bold text-neutral-900"><td colSpan={span} className="pt-2 text-right">Total {q.currency}</td><td className="pt-2 text-right">{amt(tot.total_minor)}</td></tr>
          </tfoot>
        </table>
      </div>

      {q.notes && <section className="mt-8"><p className="font-semibold text-neutral-900">Notes</p><p className="whitespace-pre-wrap">{q.notes}</p></section>}
      <section className="mt-6 break-inside-avoid">
        <p className="font-semibold text-neutral-900">Terms and conditions</p>
        <p className="whitespace-pre-wrap">{t.terms}</p>
        <p className="mt-3"><span className="font-semibold">Payment:</span> {t.payment_terms}</p>
        <p><span className="font-semibold">Validity:</span> {d.validity}</p>
      </section>
      <section className="mt-12 grid break-inside-avoid gap-10 sm:grid-cols-2">
        {[[q.created_by?.name, `Prepared for ${co.name}`], [null, `Conforme: ${cu.name}, date`]].map(([name, label]) => (
          <div key={label} className="pt-10">
            <div className="border-t border-neutral-800 pt-1">
              <p className={name ? "font-semibold text-neutral-900" : ""}>{name || "Signature over printed name"}</p>
              <p className="text-[13px] text-neutral-500">{label}</p>
            </div>
          </div>
        ))}
      </section>
    </PaperSheet>
  );
}

export default function QuotePrint() {
  const { id } = useParams();
  const { data: q, error } = useApi(`/quotations/${id}`);
  const [download, busy] = useQuotePdf(id);
  if (error) return <Alert>{error}</Alert>;
  if (!q) return null;
  return (
    <>
      <Link to={`/sales/quotations/${id}`} className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> Quotation {q.number}</Link>
      <PageHeader title={`Print quotation ${q.number}`} sub={q.customer_name}
        actions={<>
          <Button onClick={() => window.print()} title="Print, or choose Save as PDF in the print dialog"><Printer size={14} /> Print</Button>
          <Button variant="ghost" busy={busy} onClick={download}><FileDown size={14} /> PDF</Button>
        </>} />
      <div className="mx-auto max-w-[860px]"><QuotePaper q={q} /></div>
    </>
  );
}
