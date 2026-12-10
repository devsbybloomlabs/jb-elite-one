/**
 * Release an approved payment (P21 H2): money leaves the bank, so "Mark paid" opens a short confirm whose button is a
 * Slide Commit (drag the knob, or Enter or Space on it). The approval has already happened; the slide only carries out
 * the payout. Light and Off: the confirm with an ordinary button. Used on Payments and on a purchase invoice.
 */
import { useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui";
import { FormDialog, useAction } from "@/components/biz";
import { money } from "./common";

export default function ReleasePayment({ payment, payee, onDone }) {
  const [open, setOpen] = useState(false);
  const [run, busy] = useAction();
  const pay = async () => {
    if (await run("pay", () => api.post(`/finance/ap-payments/${payment.id}/paid`, {}), "Marked paid and posted")) { setOpen(false); onDone?.(); }
  };
  const who = payee || payment.payee;
  return (
    <>
      <Button variant="ghost" onClick={(e) => { e.stopPropagation(); setOpen(true); }}>Mark paid</Button>
      <FormDialog open={open} onOpenChange={setOpen} slide title="Release this payment" submitLabel="Mark paid" busy={busy === "pay"}
        slideHint="Slide to mark it paid, or press Enter" onSubmit={pay}
        description={`${money(payment.amount_minor, payment.currency)}${who ? ` to ${who}` : ""}${payment.number ? `, ${payment.number}` : ""}. It was approved; marking it paid posts it against the bank.`} />
    </>
  );
}
