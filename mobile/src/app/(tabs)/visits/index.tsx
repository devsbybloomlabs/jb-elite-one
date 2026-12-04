// Visits (MOB-03): my planned visits first, then recent ones. Cached for offline; queued check-ins show at once.
import { router } from "expo-router";
import { Pressable, Text, View } from "react-native";
import { Banner, Card, Empty, H1, H2, P, Pill, Row, Screen } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { OutboxItem } from "@/lib/outbox";
import { colors } from "@/lib/theme";
import { useApi } from "@/lib/useApi";
import { usePending } from "@/features/field/pending";
import { formatWhen, overlayVisit, sortVisits, STATUS_LABEL, Visit, visitGroup } from "@/features/field/visit";

export default function Visits() {
  const { can } = useAuth();
  const list = useApi<{ items: Visit[] }>(can("field") ? "/field/visits?mine=true&limit=100" : null);
  const pending = usePending((i: OutboxItem) => !!i.group?.startsWith("visit:"), () => { void list.reload(); });
  const items = (list.data?.items ?? []).map((v) => ({
    ...v,
    status: overlayVisit(v, pending.filter((p) => p.group === visitGroup(v.id))).status,
  }));
  const { planned, recent } = sortVisits(items);
  const waiting = pending.filter((p) => p.status !== "parked").length;

  return (
    <Screen refreshing={list.loading} onRefresh={() => void list.reload()}>
      <H1>Visits</H1>
      {!can("field") ? <Empty>Visits are for sales reps and managers.</Empty> : null}
      {list.error && !list.data ? <Banner tone="error">{`Could not load visits: ${list.error}`}</Banner> : null}
      {list.stale ? <Banner tone="warn">Offline. Showing the visits from your last sync.</Banner> : null}
      {waiting > 0 ? <Banner tone="warn">{`${waiting} visit ${waiting === 1 ? "change" : "changes"} saved offline, will sync`}</Banner> : null}

      <H2>Planned</H2>
      {planned.length === 0 && list.data ? <P muted>No planned visits.</P> : null}
      {planned.map((v) => <VisitCard key={v.id} v={v} />)}

      <H2>Recent</H2>
      {recent.length === 0 && list.data ? <P muted>No visits yet.</P> : null}
      {recent.map((v) => <VisitCard key={v.id} v={v} />)}
    </Screen>
  );
}

function VisitCard({ v }: { v: Visit & { status: string } }) {
  return (
    <Card onPress={() => router.push(`/visits/${v.id}`)} label={`Visit to ${v.customer_name}, ${STATUS_LABEL[v.status] ?? v.status}`}>
      <Row style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
        <View style={{ flex: 1, gap: 2 }}>
          <Text style={{ color: colors.text, fontSize: 17, fontWeight: "700" }}>{v.customer_name}</Text>
          <P muted>{`${v.number ?? ""} ${v.number ? "· " : ""}${formatWhen(v.planned_at)}`}</P>
          {v.purpose ? <P muted>{v.purpose}</P> : null}
        </View>
        <Pill value={STATUS_LABEL[v.status] ?? v.status} />
      </Row>
    </Card>
  );
}
