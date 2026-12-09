import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Camera, FileUp } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, TextArea, fromMinor, toMinor, useAction } from "@/components/biz";
import { CURRENCIES, money, settleLabel, today, useCategories, useRoles } from "./common";
import { fmtDay } from "../dayText";
import { enqueue, isNetworkError } from "@/lib/offline";
import { useTick } from "@/components/ui/motion/StatefulButton";
import { useFileDrop } from "@/components/ui/motion/FileDrop";

/**
 * EXP-01: capture the receipt, let the AI read it, then confirm the figures. `ClaimForm` is the whole form; the page
 * wraps it, and Home opens it in a sheet (`onSaved(claim, submitted)` then replaces the redirect to the claim).
 */
export function ClaimForm({ onSaved, stacked, formId, onBusy }) {
  const nav = useNavigate();
  const { user } = useRoles();
  const cats = useCategories();
  const [run, busy] = useAction();
  const [ticked, flash] = useTick();  // the Submit button's success tick, shown before the page moves on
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
    // P20: with no connection the photo is kept on this device and uploaded (and read) later; the claim waits behind it
    const keep = async () => {
      const id = await enqueue({ label: `Receipt: ${file.name}`, path: "/expenses/receipts", form: fd, kind: "expense_receipt", local: { name: file.name } });
      setScan({ queued: true, queuedId: id, file: { name: file.name } });
      // the card says it in place (no toast: on small screens a toast covered Save draft)
      return null;
    };
    if (!navigator.onLine) { await keep(); return; }
    const r = await run("scan", async () => {
      try { return await api.post("/expenses/receipts", fd); } catch (e) { if (isNetworkError(e)) return keep(); throw e; }
    });
    if (!r) return;
    const o = r.data.ocr;
    setScan(r.data);
    if (o.readable && o.outcome === "auto") {
      setF((p) => ({ ...p, merchant: o.merchant || p.merchant || "", date: o.date || p.date,
        amount: o.total_minor ? fromMinor(o.total_minor) : p.amount, currency: o.currency || p.currency }));
    } else {
      // FIN-23: an unread receipt must not quietly keep today's date as the receipt date: the person types it
      setF((p) => (p.date === today() ? { ...p, date: "" } : p));
    }
  };

  const [dropReceipt] = useFileDrop((file) => onFile(file), { disabled: busy === "scan" });
  const save = async (submit) => {
    const body = { company_id: f.company_id, receipt_id: scan?.id, merchant: f.merchant, date: f.date, amount_minor: toMinor(f.amount),
      currency: f.currency, category: f.category || null, description: f.description, settle_via: f.settle_via,
      advance_id: f.settle_via === "advance" ? advanceId : null, fund_id: f.settle_via === "petty_cash" ? fundId : null };
    let created = null;
    // P20: no connection: the claim (and its submit) wait in the outbox behind the receipt photo, with the time it was filed
    const later = async () => {
      const dep = scan?.queuedId ? { on: scan.queuedId, into: "field", field: "receipt_id", pick: "id" } : null;
      const form = { ...body };
      if (dep || !form.receipt_id) delete form.receipt_id;
      const label = f.merchant || "expense";
      const local = { merchant: f.merchant || "", amount_minor: body.amount_minor, currency: f.currency, date: f.date, submit };
      let cid = created?.id;
      if (!cid) cid = await enqueue({ label: `Claim: ${label}`, path: "/expenses/claims", form, kind: "expense_claim", local, dep });
      if (submit) {
        await enqueue({ label: `Submit claim: ${label}`, kind: "expense_submit", form: {},
          path: created?.id ? `/expenses/claims/${created.id}/submit` : "/expenses/claims/{id}/submit",
          dep: created?.id ? undefined : { on: cid, into: "path", pick: "id" } });
      }
      toast.message("Saved on this device. The claim sends with this time when you are back online.");
      return { offline: true };
    };
    if (!navigator.onLine) {
      await later();
      if (onSaved) onSaved(null, submit); else nav("/expenses");
      return;
    }
    const r = await run(submit ? "submit" : "draft", async () => {
      try {
        created = (await api.post("/expenses/claims", body)).data;
        if (submit) await api.post(`/expenses/claims/${created.id}/submit`);
      } catch (e) { if (isNetworkError(e)) return later(); throw e; }
      return created;
    });
    if (r?.offline) { if (onSaved) onSaved(null, submit); else nav("/expenses"); return; }
    if (r && submit) await flash("submit");
    if (r && !onSaved) toast.success(submit ? "Claim sent for approval" : "Draft saved");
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
          {/* the buttons also take a dropped receipt on a computer (File Upload); camera capture stays on the phone button */}
          <div {...dropReceipt} className="-m-2 flex flex-wrap items-center gap-2 rounded-2xl border border-dashed border-transparent p-2 transition-colors data-[over]:border-jb data-[over]:bg-jb/10">
            <Button type="button" onClick={() => camera.current?.click()} busy={busy === "scan"}><Camera size={16} /> Take photo</Button>
            <Button type="button" variant="ghost" onClick={() => upload.current?.click()}><FileUp size={16} /> Upload photo or PDF</Button>
            <span className="hidden text-xs text-white/40 [@media(pointer:fine)]:inline">or drop it here</span>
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
          {scan?.queued && (
            <div className="mt-4 space-y-2 text-sm" data-testid="receipt-queued">
              <Alert kind="info">The receipt is saved on this device. It is uploaded and read when you are back online. Type the figures below.</Alert>
              {shot?.url && <img src={shot.url} alt={`Receipt ${shot.name}`} className="max-h-56 w-auto max-w-full rounded-xl border border-white/10 object-contain" />}
            </div>
          )}
          {!ocr && !scan?.queued && <p className="mt-3 text-sm text-white/50">No receipt? You can still fill in the claim; it will be flagged for Finance.</p>}
        </Card>

        <Card title="2. Claim">
          <form id={formId} className="space-y-3" onSubmit={(e) => { e.preventDefault(); save(!e.nativeEvent.submitter?.dataset.draft); }}>
            {companies.length > 1 && <Select label="Company" value={f.company_id} onChange={set("company_id")} options={companies} />}
            <Input label="Merchant" value={f.merchant || ""} onChange={set("merchant")} placeholder="Where you paid" />
            <div className="grid grid-cols-1 gap-3 min-[420px]:grid-cols-2">
              <div>
                <Input label="Receipt date" type="date" required value={f.date} max={today()} onChange={set("date")} />
                {ocr && !f.date && <p className="mt-1 text-xs text-amber-300">Enter the date printed on the receipt.</p>}
              </div>
              <Select label="Currency" value={f.currency} onChange={set("currency")} options={CURRENCIES} />
            </div>
            <Input label="Amount" required inputMode="decimal" value={f.amount || ""} onChange={set("amount")} placeholder="0.00" />
            <Select label="Category" value={f.category} onChange={set("category")}
              options={[{ value: "", label: "Let the AI pick" }, ...cats.items.map((c) => ({ value: c.key, label: c.label }))]} />
            <TextArea label="What was it for" rows={2} value={f.description || ""} onChange={set("description")} />
            <Select label="Paid with" value={f.settle_via} onChange={set("settle_via")}
              options={["reimbursement", "advance", "petty_cash"].map((v) => ({ value: v, label: settleLabel(v) }))} />
            {f.settle_via === "advance" && (
              <Select label="Cash advance" value={advanceId} onChange={set("advance_id")}
                options={[{ value: "", label: advs?.items?.length ? "Choose" : "No open advance" }, ...(advs?.items || []).map((a) => ({ value: a.id, label: `${a.number} · ${money(a.amount_minor, a.currency)}` }))]} />
            )}
            {f.settle_via === "petty_cash" && (
              <Select label="Petty cash fund" value={fundId} onChange={set("fund_id")}
                options={[{ value: "", label: funds?.items?.length ? "Choose" : "No fund for this company" }, ...(funds?.items || []).map((x) => ({ value: x.id, label: x.name }))]} />
            )}
            <div className={stacked ? "hidden" : "flex flex-wrap gap-2 pt-2"}>
              <Button info="Submit for approval" type="submit" state={busy === "submit" ? "busy" : ticked === "submit" ? "done" : undefined}>Submit for approval</Button>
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
