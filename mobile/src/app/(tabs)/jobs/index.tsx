// MOB-03 my jobs: the engineer's work orders and tickets, cached so the list opens offline (MOB-05).
import { router } from "expo-router";
import { StyleSheet, Text, View } from "react-native";
import { Banner, Card, Empty, H1, H2, P, Pill, Row, Screen } from "@/components/ui";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { colors, space } from "@/lib/theme";
import { effectiveStatus, queuedSteps, waitingOnConnection } from "@/features/jobs/queue";
import { MyJobs, WorkOrder } from "@/features/jobs/api";
import { useOutboxItems } from "@/features/jobs/useOutboxItems";
import { when } from "@/features/jobs/format";

export default function Jobs() {
  const { can } = useAuth();
  const allowed = can("service");
  const { data, error, loading, stale, reload } = useApi<MyJobs>(allowed ? "/service/me/jobs" : null);
  const queue = useOutboxItems();
  if (!allowed) return <Screen><Empty>Jobs are for field service engineers.</Empty></Screen>;

  const jobs = data?.work_orders ?? [];
  const tickets = data?.tickets ?? [];
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <H1>My jobs</H1>
      {stale ? <Banner tone="warn">You are offline. Showing the jobs from your last connection.</Banner> : null}
      {error && !data ? <Banner tone="error">{error}</Banner> : null}
      {!data && loading ? <P muted>Loading your jobs...</P> : null}
      {data && jobs.length === 0 ? <Empty>No work orders are booked for you.</Empty> : null}
      {jobs.map((w: WorkOrder) => {
        const queued = queuedSteps(queue, w.id);
        const status = effectiveStatus(w.status, queued);
        return (
          <Card key={w.id} label={`Open job ${w.number}, ${w.customer_name}`} onPress={() => router.push(`/jobs/${w.id}`)}>
            <Row style={{ justifyContent: "space-between" }}>
              <Text style={s.number}>{w.number}</Text>
              <Pill value={status} />
            </Row>
            <P style={{ fontWeight: "700" }}>{w.customer_name}</P>
            <P muted>{w.subject || w.type}</P>
            <P muted>{when(w.scheduled_start)}</P>
            {queued.length > 0 ? (
              <P style={{ color: waitingOnConnection(queued) ? colors.warn : colors.danger }}>
                {waitingOnConnection(queued) ? "Saved offline, will sync" : "A step was refused. Open the job for details."}
              </P>
            ) : null}
          </Card>
        );
      })}
      {tickets.length > 0 ? <H2>Open tickets</H2> : null}
      {tickets.map((t) => (
        <View key={t.id} style={s.ticket} accessibilityLabel={`Ticket ${t.number}, ${t.subject}`}>
          <Row style={{ justifyContent: "space-between" }}>
            <Text style={s.number}>{t.number}</Text>
            <Pill value={t.status} />
          </Row>
          <P>{t.subject}</P>
          <P muted>{t.priority} priority</P>
        </View>
      ))}
    </Screen>
  );
}

const s = StyleSheet.create({
  number: { color: colors.blueSoft, fontWeight: "700", fontSize: 15 },
  ticket: { backgroundColor: colors.card, borderColor: colors.border, borderWidth: 1, borderRadius: 10, padding: space(4), gap: space(1) },
});
