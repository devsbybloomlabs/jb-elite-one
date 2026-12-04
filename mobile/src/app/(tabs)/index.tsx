// Today: what needs the user now, with links into each tab.
import { router } from "expo-router";
import { Card, H1, H2, P, Pill, Row, Screen } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { greetingName } from "@/lib/names";
import { useApi } from "@/lib/useApi";
import { workOrdersLine } from "@/features/jobs/format";

export default function Today() {
  const { user, can } = useAuth();
  const visits = useApi<{ items: any[] }>(can("field") ? "/field/visits?mine=true&status=planned&limit=5" : null);
  const jobs = useApi<{ work_orders: any[]; tickets: any[]; work_orders_total?: number }>(can("service") ? "/service/me/jobs" : null);
  const approvals = useApi<{ items: any[] } | any[]>("/approvals/inbox");
  const unread = useApi<{ count: number }>("/notifications/unread-count");
  const nApprovals = Array.isArray(approvals.data) ? approvals.data.length : approvals.data?.items?.length ?? 0;
  const refresh = () => { void visits.reload(); void jobs.reload(); void approvals.reload(); void unread.reload(); };
  return (
    <Screen refreshing={visits.loading || jobs.loading} onRefresh={refresh}>
      <H1>{`Hello, ${greetingName(user?.name)}`}</H1>
      {can("field") ? (
        <Card onPress={() => router.push("/visits")} label="Planned visits">
          <H2>Planned visits</H2>
          <P muted>{visits.data ? `${visits.data.items.length} coming up` : "Loading"}</P>
        </Card>
      ) : null}
      {can("service") ? (
        <Card onPress={() => router.push("/jobs")} label="My jobs">
          <H2>My jobs</H2>
          <P muted>{jobs.data ? workOrdersLine(jobs.data) : "Loading"}</P>
        </Card>
      ) : null}
      <Card onPress={() => router.push("/approvals")} label="Approvals waiting for me">
        <Row><H2>Approvals</H2>{nApprovals ? <Pill value={`${nApprovals} waiting`} /> : null}</Row>
        <P muted>{nApprovals ? "Waiting for your decision" : "Nothing waiting"}</P>
      </Card>
      <Card onPress={() => router.push("/alerts")} label="Alerts">
        <H2>Alerts</H2>
        <P muted>{`${unread.data?.count ?? 0} unread`}</P>
      </Card>
    </Screen>
  );
}
