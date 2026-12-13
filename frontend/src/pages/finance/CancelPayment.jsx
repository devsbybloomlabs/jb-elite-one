/**
 * Cancel a supplier payment that is not paid yet (P28 FLOW4-9): waiting for approval, or approved but not released.
 * The amount it held on the invoice is given back and its approval leaves the queue. The person says why in the dialog;
 * the reason is kept on the payment and in the audit trail.
 */
import { useState } from "react";
import { api } from "@/lib/api";
import { Button, Input } from "@/components/ui";
import { FormDialog, useAction } from "@/components/biz";
import { money } from "./common";

export default function CancelPayment({ payment, onDone }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [run, busy] = useAction();
  const submit = async () => {
    if (reason.trim().length < 3) return;
    if (await run("cancel", () => api.post(`/finance/ap-payments/${payment.id}/cancel`, { reason: reason.trim() }), "Payment cancelled")) {
      setOpen(false);
      setReason("");
      onDone?.();
    }
  };
  return (
    <>
      <Button variant="ghost" data-testid="cancel-payment" onClick={(e) => { e.stopPropagation(); setOpen(true); }}>Cancel</Button>
      <FormDialog open={open} onOpenChange={setOpen} busy={busy === "cancel"} onSubmit={submit} hold submitLabel="Cancel payment" cancelLabel="Keep it"
        title="Cancel this payment?" submitDisabled={reason.trim().length < 3}
        description={`${money(payment.amount_minor, payment.currency)}${payment.number ? `, ${payment.number}` : ""} has not been paid. Cancelling gives the amount back to the invoice and takes it out of the approver's queue.`}>
        <Input label="Reason" required value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Supplier sent a corrected invoice" />
      </FormDialog>
    </>
  );
}
