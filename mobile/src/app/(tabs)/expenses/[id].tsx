// One claim (MOB-03): status, amount, receipt, and for a draft: submit or discard. Submit and discard go through
// the offline outbox, so a draft can be submitted without signal and it is sent once the phone is back online.
import { Stack, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { OfflineNote } from "@/features/home/components";
import { Banner, Button, Card, Empty, H1, H2, P, Pill, Row, Screen } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { outbox, OutboxItem } from "@/lib/outbox";
import { colors } from "@/lib/theme";
import { useApi } from "@/lib/useApi";
import { formatDay, formatMinor } from "@/features/expenses/money";
import { noticeFor, Notice } from "@/features/field/notices";
import { usePending } from "@/features/field/pending";

// Dark header like the other tabs (the native default is white)
const headerTheme = { headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text, headerTitleStyle: { fontWeight: "700" as const } };

type Claim = {
  offline?: { captured_at?: string; received_at?: string } | null;
  id: string; number?: string; merchant?: string | null; date?: string; status: string; description?: string | null;
  category?: string | null; settle_via?: string; original?: { amount_minor: number; currency: string };
  receipt?: { ocr?: { duplicate_of?: string } } | null; ai?: { status?: string } | null; budget?: { over?: boolean } | null;
};

export default function ClaimDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { can } = useAuth();
  const claim = useApi<Claim>(`/expenses/claims/${id}`);
  const group = `expense:${id}`;
  const pending = usePending((i: OutboxItem) => i.group === group, () => { void claim.reload(); });
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);

  if (claim.error && !claim.data) return <Screen><Banner tone="error">{`Could not open this claim: ${claim.error}`}</Banner></Screen>;
  if (!claim.data) return <Screen refreshing={claim.loading}><P muted>Loading claim…</P></Screen>;
  const c = claim.data;
  const canEdit = can("expenses", "create");
  const amount = c.original ? formatMinor(c.original.amount_minor, c.original.currency) : "No amount";

  async function run(label: string, path: string, method?: string) {
    setBusy(true);
    try {
      const item = await outbox.submit({ label, group, path, method });
      setNotice(item.status === "waiting" || item.status === "sending" ? null : noticeFor(item, "Done"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Stack.Screen options={{ headerShown: true, title: c.number ?? "Claim", headerBackTitle: "Expenses", ...headerTheme }} />
      <Screen refreshing={claim.loading} onRefresh={() => void claim.reload()}>
        <H1>{c.merchant || "No merchant"}</H1>
        <Row style={{ flexWrap: "wrap" }}>
          <Pill value={c.status} />
          <P muted>{c.number ?? "Draft"}</P>
        </Row>
        {claim.stale ? <Banner tone="warn">Offline. Showing this claim as it was at your last sync.</Banner> : null}
        {pending.filter((p) => p.status !== "parked").map((p) => (
          <Banner key={p.id} tone="warn">{`${p.label}: Saved offline, will sync`}</Banner>
        ))}
        {pending.filter((p) => p.status === "parked").map((p) => (
          <Card key={p.id} style={{ borderColor: colors.danger }}>
            <P style={{ fontWeight: "700" }}>{`${p.label} was not accepted`}</P>
            <P>{p.error || "The server refused this change."}</P>
            <Row style={{ flexWrap: "wrap" }}>
              {p.conflict ? null : <Button title="Try again" variant="ghost" onPress={() => void outbox.retry(p.id)} />}
              <Button title="Remove" variant="danger" onPress={() => void outbox.remove(p.id)} />
            </Row>
          </Card>
        ))}
        {notice ? <Banner tone={notice.tone}>{notice.text}</Banner> : null}

        <Card>
          <H2>Claim</H2>
          <P>{`Amount: ${amount}`}</P>
          <P>{`Date: ${formatDay(c.date)}`}</P>
          <P>{`Receipt: ${c.receipt ? "attached" : "none"}`}</P>
          <OfflineNote offline={c.offline} />
          {c.description ? <P>{`Note: ${c.description}`}</P> : null}
          {c.status === "submitted" ? <P muted>Waiting for approval. You will see the result in Approvals and here.</P> : null}
          {c.ai?.status === "unsure" ? <P muted>Finance will check the receipt.</P> : null}
          {c.budget?.over ? <P muted>Over budget, so management will also approve it.</P> : null}
        </Card>

        {c.status === "draft" && canEdit ? (
          <>
            <Button title="Submit claim" busy={busy} label="Submit claim for approval" onPress={() => void run(`Submit claim: ${c.merchant ?? c.number ?? ""}`, `/expenses/claims/${id}/submit`)} />
            <Button title="Discard draft" variant="danger" disabled={busy} label="Discard this draft claim"
              onPress={() => void run(`Discard draft: ${c.merchant ?? c.number ?? ""}`, `/expenses/claims/${id}`, "DELETE")} />
          </>
        ) : null}
        {c.status === "draft" && !canEdit ? <Empty>Drafts are managed by the person who made them.</Empty> : null}
      </Screen>
    </>
  );
}
