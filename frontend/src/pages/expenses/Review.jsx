import { useApi } from "@/lib/useApi";
import { Alert, PageHeader } from "@/components/ui";
import { Card } from "@/components/biz";
import { ClaimList, Figure } from "./common";

/** EXP-05: receipts the AI is unsure of and claims over budget, for Finance. */
export default function Review() {
  const { data, error } = useApi("/expenses/claims", { review: true });
  const { data: s } = useApi("/expenses/summary");
  return (
    <>
      <PageHeader title="Review queue" sub="Receipts the AI is unsure of and claims over budget. Open one to check the receipt and the budget." />
      <section className="card mb-5 grid grid-cols-2 gap-6 p-5 sm:grid-cols-3">
        <Figure value={s?.review ?? "-"} name="To review" tone={s?.review ? "amber" : undefined} />
        <Figure value={s?.to_release ?? "-"} name="Advances to release" />
        <Figure value={s?.overdue_advances ?? "-"} name="Overdue advances" tone={s?.overdue_advances ? "red" : undefined} />
      </section>
      {error && <Alert>{error}</Alert>}
      <Card title="Needs a look">
        <ClaimList items={data?.items} showWho empty="Nothing to review." />
      </Card>
    </>
  );
}
