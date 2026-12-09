// Expenses (MOB-03 receipt capture): my claims, and a button to start a new one. Claims saved offline show here
// until they reach the server.
import { router, useLocalSearchParams } from "expo-router";
import { Text, View } from "react-native";
import { Banner, Button, Card, Empty, H1, H2, P, Pill, Row, Screen } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { outbox, OutboxItem } from "@/lib/outbox";
import { colors } from "@/lib/theme";
import { useApi } from "@/lib/useApi";
import { formatDay, formatMinor } from "@/features/expenses/money";
import { usePending } from "@/features/field/pending";

type Claim = { id: string; number?: string; merchant?: string | null; date?: string; status: string;
  original?: { amount_minor: number; currency: string } };

export default function Expenses() {
  const { can } = useAuth();
  const { queued } = useLocalSearchParams<{ queued?: string }>();
  const claims = useApi<{ items: Claim[] }>(can("expenses") ? "/expenses/claims?scope=mine&limit=100" : null);
  const pending = usePending((i: OutboxItem) => !!i.group?.startsWith("expense"), () => { void claims.reload(); });
  const waiting = pending.filter((p) => p.status !== "parked");

  return (
    <Screen refreshing={claims.loading} onRefresh={() => void claims.reload()}>
      <H1>Expenses</H1>
      {can("expenses", "create") ? (
        <Button title="New claim" label="New expense claim" onPress={() => router.push("/expenses/new")} />
      ) : null}
      {claims.error && !claims.data ? <Banner tone="error">{`Could not load claims: ${claims.error}`}</Banner> : null}
      {claims.stale ? <Banner tone="warn">Offline. Showing your claims from the last sync.</Banner> : null}
      {queued && waiting.length > 0 ? (
        <Banner tone="info">{queued === "submit"
          ? "No connection. Your claim is saved on this phone. It will be created and submitted for approval when you are back online."
          : "No connection. Your claim is saved on this phone as a draft. It will reach JB Elite when you are back online."}</Banner>
      ) : null}
      {waiting.length > 0 ? (
        <Banner tone="warn">{`${waiting.length} claim ${waiting.length === 1 ? "change" : "changes"} saved offline, will sync`}</Banner>
      ) : null}
      {pending.filter((p) => p.status === "parked").map((p) => (
        <Card key={p.id} style={{ borderColor: colors.danger }}>
          <P style={{ fontWeight: "700" }}>{`${p.label} was not accepted`}</P>
          <P>{p.error || "The server refused this claim."}</P>
          <Row style={{ flexWrap: "wrap" }}>
            {p.conflict ? null : <Button title="Try again" variant="ghost" onPress={() => void outbox.retry(p.id)} />}
            <Button title="Remove" variant="danger" onPress={() => void outbox.remove(p.id)} />
          </Row>
        </Card>
      ))}

      <H2>My claims</H2>
      {claims.data && (claims.data.items?.length ?? 0) === 0 ? <Empty>No claims yet. Tap New claim to add a receipt.</Empty> : null}
      {(claims.data?.items ?? []).map((c) => (
        <Card key={c.id} onPress={() => router.push(`/expenses/${c.id}`)} label={`Claim ${c.number ?? ""} ${c.merchant ?? ""}, ${c.status}`}>
          <Row style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={{ color: colors.text, fontSize: 16, fontWeight: "700" }}>{c.merchant || "No merchant"}</Text>
              <P muted>{`${c.number ?? "Draft"} · ${formatDay(c.date)}`}</P>
            </View>
            <Pill value={c.status} />
          </Row>
          <P>{c.original ? formatMinor(c.original.amount_minor, c.original.currency) : ""}</P>
        </Card>
      ))}
    </Screen>
  );
}
