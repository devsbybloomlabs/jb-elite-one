/**
 * Cancel a supplier payment that is not paid yet (P28 FLOW4-9): waiting for approval, or approved but not released.
 * The amount it held on the invoice is given back and its approval leaves the queue. Confirmed through useConfirm.
 */
import { api } from "@/lib/api";
import { Button } from "@/components/ui";
import { useAction, useConfirm } from "@/components/biz";
import { money } from "./common";

export default function CancelPayment({ payment, onDone }) {
  const [confirmUi, ask] = useConfirm();
  const [run, busy] = useAction();
  return (
    <>
      {confirmUi}
      <Button variant="ghost" busy={busy === "cancel"} data-testid="cancel-payment"
        onClick={(e) => { e.stopPropagation(); ask({ title: "Cancel this payment?", action: "Cancel payment", keep: "Keep it",
          text: `${money(payment.amount_minor, payment.currency)}${payment.number ? `, ${payment.number}` : ""} has not been paid. Cancelling gives the amount back to the invoice and takes it out of the approver's queue.` },
        async () => { if (await run("cancel", () => api.post(`/finance/ap-payments/${payment.id}/cancel`, { reason: "Cancelled in Treasury" }), "Payment cancelled")) onDone?.(); }); }}>
        Cancel
      </Button>
    </>
  );
}
