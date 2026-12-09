import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Camera, FileUp } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, TextArea, fromMinor, toMinor, useAction } from "@/components/biz";
import { CURRENCIES, money, today, useCategories, useRoles } from "./common";
import { fmtDay } from "../dayText";

/**
 * EXP-01: capture the receipt, let the AI read it, then confirm the figures. `ClaimForm` is the whole form; the page
 * wraps it, and Home opens it in a sheet (`onSaved(claim, submitted)` then replaces the redirect to the claim).
 */
export function ClaimForm({ onSaved, stacked, formId, onBusy }) {
  const nav = useNavigate();
  const { user } = useRoles();
  const cats = useCategories();
  const [run, busy] = useAction();
  const camera = useRef(null);
  const upload = useRef(null);
  const companies = (user?.company_ids || []).filter((c) => c !== "*");
  const [f, setF] = useState({ company_id: companies[0] || "JBE-PH", date: today(), currency: "PHP", category: "", settle_via: "reimbursement" });
  const [scan, setScan] = useState(null);
  const [shot, setShot] = useState(null);  // local preview of the chosen file so the right receipt is seen to be attached
  useEffect(() => () => { if (shot?.url) URL.revokeObjectURL(shot.url); }, [shot]);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const { data: advs } = useApi(f.settle_via === "advance" ? "/expenses/advances" : null, { scope: "mine", status: "open" });
  const { data: funds } = useApi(f.settle_via === "petty_cash" ? "/expenses/funds/options" : null, { company_id: f.company_id });

  // when there is exactly one open advance or one fund for the company, it is the one they mean
  const advanceId = f.advance_id || (advs?.items?.length === 1 ? advs.items[0].id : "");
  const fundId = f.fund_id || (funds?.items?.length === 1 ? funds.items[0].id : "");

  const onFile = async (file) => {
    if (!file) return;
    setShot({ url: file.type.startsWith("image/") ? URL.createObjectURL(file) : null, name: file.name });
    const fd = new FormData();
    fd.append("file", file);
    fd.append("company_id", f.company_id);
    const r = await run("scan", () => api.post("/expenses/receipts", fd));
    if (!r) return;
    const o = r.data.ocr;
    setScan(r.data);
    if (o.readable && o.outcome === "auto") {
      setF((p) => ({ ...p, merchant: o.merchant || p.merchant || "", date: o.date || p.date,
        amount: o.total_minor ? fromMinor(o.total_minor) : p.amount, currency: o.currency || p.currency }));
    }
  };

  const save = async (submit) => {
    const body = { company_id: f.company_id, receipt_id: scan?.id, merchant: f.merchant, date: f.date, amount_minor: toMinor(f.amount),
      currency: f.currency, category: f.category || null, description: f.description, settle_via: f.settle_via,
      advance_id: f.settle_via === "advance" ? advanceId : null, fund_id: f.settle_via === "petty_cash" ? fundId : null };
    let created = null;
    const r = await run(submit ? "submit" : "draft", async () => {
      created = (await api.post("/expenses/claims", body)).data;
      if (submit) await api.post(`/expenses/claims/${created.id}/submit`);
      return created;
    }, onSaved ? undefined : submit ? "Claim sent for approval" : "Draft saved");
    // the draft exists even when submitting it failed: open it there (fix and resubmit) instead of creating a second one
    if (r || created) {
      if (onSaved) onSaved(r || created, submit && !!r);
      else nav(`/expenses/claims/${(r || created).id}`);
    }
  };

  useEffect(() => { onBusy?.(busy); }, [busy]); // eslint-disable-line react-hooks/exhaustive-deps
  const ocr = scan?.ocr;
  return (
    <>
      <div className={stacked ? "grid gap-5" : "grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]"}>
        <Card title="1. Receipt">
          <div className="flex flex-wrap gap-2">
            <Button type="button" onClick={() => camera.current?.click()} busy={busy === "scan"}><Camera size={16} /> Take photo</Button>
            <Button type="button" variant="ghost" onClick={() => upload.current?.click()}><FileUp size={16} /> Upload photo or PDF</Button>
          </div>
          {busy === "scan" && <p role="status" className="mt-3 text-sm text-white/60">Reading the receipt. This takes a few seconds.</p>}
          {/* camera on phones; the second input allows PDFs and gallery picks */}
          <input ref={camera} type="file" accept="image/*,application/pdf" capture="environment" className="hidden" aria-label="Take receipt photo"
            onChange={(e) => onFile(e.target.files?.[0])} />
          <input ref={upload} type="file" accept="image/*,application/pdf" className="hidden" aria-label="Receipt file"
            data-testid="receipt-file" onChange={(e) => onFile(e.target.files?.[0])} />
          {ocr && (
            <div className="mt-4 space-y-2 text-sm" data-testid="ocr-result">
              {ocr.readable && ocr.outcome === "auto" ? (
                <Alert kind="info">Read {ocr.merchant || "the receipt"}: {ocr.total_minor ? money(ocr.total_minor, ocr.currency || f.currency) : "no total"}{ocr.date ? ` on ${fmtDay(ocr.date)}` : ""} ({Math.round(ocr.confidence * 100)}% sure). Check the figures below.</Alert>
              ) : (
                <Alert kind="warning">The photo is saved, but it wasn't clear enough to read. Type the merchant, date and amount from the receipt, or retake the photo in better light.</Alert>
              )}
              {scan.duplicate_of && <Alert kind="warning">This receipt is already on claim {scan.duplicate_of}.</Alert>}
              {shot?.url
                ? <img src={shot.url} alt={`Receipt ${scan.file?.name || shot.name}`} className="max-h-56 w-auto max-w-full rounded-xl border border-white/10 object-contain" />
                : <p className="inline-flex items-center gap-1.5 rounded-xl bg-white/[0.04] px-3 py-2 text-white/70"><FileUp size={15} /> PDF attached</p>}
              <p className="text-xs text-white/50">{scan.file?.name}</p>
            </div>
          )}
          {!ocr && <p className="mt-3 text-sm text-white/50">No receipt? You can still fill in the claim; it will be flagged for Finance.</p>}
        </Card>

        <Card title="2. Claim">
          <form id={formId} className="space-y-3" onSubmit={(e) => { e.preventDefault(); save(!e.nativeEvent.submitter?.dataset.draft); }}>
            {companies.length > 1 && <Select label="Company" value={f.company_id} onChange={set("company_id")} options={companies} />}
            <Input label="Merchant" value={f.merchant || ""} onChange={set("merchant")} placeholder="Where you paid" />
            <div className="grid grid-cols-1 gap-3 min-[420px]:grid-cols-2">
              <Input label="Receipt date" type="date" required value={f.date} max={today()} onChange={set("date")} />
              <Select label="Currency" value={f.currency} onChange={set("currency")} options={CURRENCIES} />
            </div>
            <Input label="Amount" required inputMode="decimal" value={f.amount || ""} onChange={set("amount")} placeholder="0.00" />
            <Select label="Category" value={f.category} onChange={set("category")}
              options={[{ value: "", label: "Let the AI pick" }, ...cats.items.map((c) => ({ value: c.key, label: c.label }))]} />
            <TextArea label="What was it for" rows={2} value={f.description || ""} onChange={set("description")} />
            <Select label="Paid with" value={f.settle_via} onChange={set("settle_via")}
              options={[{ value: "reimbursement", label: "My own money (paid back in payroll)" }, { value: "advance", label: "A cash advance I received" },
                { value: "petty_cash", label: "Petty cash" }]} />
            {f.settle_via === "advance" && (
              <Select label="Cash advance" value={advanceId} onChange={set("advance_id")}
                options={[{ value: "", label: advs?.items?.length ? "Choose" : "No open advance" }, ...(advs?.items || []).map((a) => ({ value: a.id, label: `${a.number} · ${money(a.amount_minor, a.currency)}` }))]} />
            )}
            {f.settle_via === "petty_cash" && (
              <Select label="Petty cash fund" value={fundId} onChange={set("fund_id")}
                options={[{ value: "", label: funds?.items?.length ? "Choose" : "No fund for this company" }, ...(funds?.items || []).map((x) => ({ value: x.id, label: x.name }))]} />
            )}
            <div className={stacked ? "hidden" : "flex flex-wrap gap-2 pt-2"}>
              <Button info="Submit for approval" type="submit" busy={busy === "submit"}>Submit for approval</Button>
              <Button type="button" variant="ghost" busy={busy === "draft"} onClick={() => save(false)}>Save draft</Button>
            </div>
          </form>
        </Card>
      </div>
    </>
  );
}

export default function NewClaim() {
  return (
    <>
      <Link to="/expenses" className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> My claims</Link>
      <PageHeader title="New claim" sub="One claim per receipt. The AI reads the receipt and checks it before it goes for approval." />
      <ClaimForm />
    </>
  );
}
