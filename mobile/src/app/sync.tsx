// Pending sync (MOB-05): what is still queued, what the server refused and why, retry or remove.
import { Redirect } from "expo-router";
import { useEffect, useState } from "react";
import { Banner, Button, Card, Empty, H2, Loading, P, Pill, Row, Screen } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { outbox, OutboxItem } from "@/lib/outbox";

export default function Sync() {
  const { ready, user } = useAuth();
  const [items, setItems] = useState<OutboxItem[]>([]);
  useEffect(() => outbox.subscribe(setItems), []);
  if (!ready) return <Loading />;
  if (!user) return <Redirect href="/login" />;
  return (
    <Screen>
      {!items.length ? <Empty>Everything is synced.</Empty> : null}
      {outbox.paused && items.length ? <Banner tone="warn">Sign in again to send these changes.</Banner> : null}
      {items.length ? <Button title="Sync now" onPress={() => void outbox.syncNow()} /> : null}
      {items.map((i) => (
        <Card key={i.id}>
          <Row><H2>{i.label}</H2></Row>
          <Pill value={i.status === "parked" ? "needs attention" : i.status} />
          <P muted>{`Saved ${new Date(i.created_at).toLocaleString()}`}</P>
          {i.error ? <P>{i.error}</P> : null}
          {i.status !== "sending" ? (
            <Row>
              {i.conflict ? null : <Button title="Retry" variant="ghost" label={`Retry ${i.label}`} onPress={() => void outbox.retry(i.id)} />}
              <Button title="Remove" variant="danger" label={`Remove ${i.label}`} onPress={() => void outbox.remove(i.id)} />
            </Row>
          ) : null}
        </Card>
      ))}
    </Screen>
  );
}
