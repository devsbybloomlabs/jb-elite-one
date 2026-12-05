// Notifications (the same list as the web bell). Tapping one marks it read and opens the matching screen.
import { router } from "expo-router";
import { Button, Card, Empty, H2, Loading, P, Screen } from "@/components/ui";
import { request } from "@/lib/api";
import { linkToRoute } from "@/lib/links";
import { useApi } from "@/lib/useApi";

export default function Alerts() {
  const { data, loading, reload, stale } = useApi<{ items: any[] }>("/notifications?limit=50");
  if (!data && loading) return <Loading />;
  const open = async (n: any) => {
    try { await request(`/notifications/${n.id}/read`, { method: "POST" }); } catch { /* offline: fine */ }
    const to = linkToRoute(n.link);
    if (to) router.push(to as any); else void reload();
  };
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      {stale ? <P muted>Offline: showing the last list</P> : null}
      {data?.items?.length ? (
        <Button variant="ghost" title="Mark all read" onPress={() => { request("/notifications/read-all", { method: "POST" }).then(() => reload(), () => undefined); }} />
      ) : null}
      {!data?.items?.length ? <Empty>No alerts</Empty> : data.items.map((n) => (
        <Card key={n.id} onPress={() => open(n)} label={n.title}>
          <H2>{`${n.read ? "" : "● "}${n.title}`}</H2>
          {n.body ? <P muted>{n.body}</P> : null}
        </Card>
      ))}
    </Screen>
  );
}
