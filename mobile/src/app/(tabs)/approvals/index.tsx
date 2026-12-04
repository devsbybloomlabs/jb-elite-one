// Approvals on the go (MOB-03): what is waiting for my decision. Decisions queued offline show at once.
import { router } from "expo-router";
import { Text, View } from "react-native";
import { Banner, Card, Empty, H1, H2, P, Pill, Row, Screen } from "@/components/ui";
import { OutboxItem } from "@/lib/outbox";
import { colors } from "@/lib/theme";
import { useApi } from "@/lib/useApi";
import { formatMinor } from "@/features/expenses/money";
import { queuedDecision } from "@/features/approvals/decision";
import { usePending } from "@/features/field/pending";
import { formatWhen } from "@/features/field/visit";

type Approval = { id: string; title: string; doc_type: string; amount_minor?: number | null; currency?: string | null;
  requester?: { name?: string } | null; created_at?: string | null };

export default function Approvals() {
  const inbox = useApi<{ items: Approval[] }>("/approvals/inbox");
  const pending = usePending((i: OutboxItem) => !!i.group?.startsWith("approval:"), () => { void inbox.reload(); });
  const items = inbox.data?.items ?? [];
  const waiting = pending.filter((p) => p.status !== "parked").length;

  return (
    <Screen refreshing={inbox.loading} onRefresh={() => void inbox.reload()}>
      <H1>Approvals</H1>
      {inbox.error && !inbox.data ? <Banner tone="error">{`Could not load approvals: ${inbox.error}`}</Banner> : null}
      {inbox.stale ? <Banner tone="warn">Offline. Showing what was waiting at your last sync.</Banner> : null}
      {waiting > 0 ? <Banner tone="warn">{`${waiting} decision${waiting === 1 ? "" : "s"} saved offline, will sync`}</Banner> : null}
      {inbox.data && items.length === 0 ? <Empty>Nothing waiting for your decision.</Empty> : null}
      <H2>Waiting for me</H2>
      {items.map((a) => {
        const decided = queuedDecision(pending.map((p) => ({ path: p.path, status: p.status, json: p.json })), a.id);
        return (
          <Card key={a.id} onPress={() => router.push(`/approvals/${a.id}`)} label={`Review ${a.title}`}>
            <Row style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={{ color: colors.text, fontSize: 16, fontWeight: "700" }}>{a.title}</Text>
                <P muted>{`${a.requester?.name ?? "Requested"} · ${formatWhen(a.created_at)}`}</P>
              </View>
              {decided ? <Pill value={`${decided} (saving)`} /> : <Pill value={a.doc_type.replace(/_/g, " ")} />}
            </Row>
            {a.amount_minor != null ? <P>{formatMinor(a.amount_minor, a.currency)}</P> : null}
          </Card>
        );
      })}
    </Screen>
  );
}
