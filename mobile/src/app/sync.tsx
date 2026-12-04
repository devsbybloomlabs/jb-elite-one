// Pending sync (MOB-05): what is still queued, what the server refused and why, retry or remove.
import { useEffect, useState } from "react";
import { Button, Card, Empty, H2, P, Pill, Row, Screen } from "@/components/ui";
import { outbox, OutboxItem } from "@/lib/outbox";

export default function Sync() {
  const [items, setItems] = useState<OutboxItem[]>([]);
  useEffect(() => outbox.subscribe(setItems), []);
  return (
    <Screen>
      {!items.length ? <Empty>Everything is synced.</Empty> : null}
      {items.length ? <Button title="Sync now" onPress={() => void outbox.flush()} /> : null}
      {items.map((i) => (
        <Card key={i.id}>
          <Row><H2>{i.label}</H2></Row>
          <Pill value={i.status === "parked" ? "needs attention" : i.status} />
          <P muted>{`Saved ${new Date(i.created_at).toLocaleString()}`}</P>
          {i.error ? <P>{i.error}</P> : null}
          <Row>
            <Button title="Retry" variant="ghost" label={`Retry ${i.label}`} onPress={() => void outbox.retry(i.id)} />
            {i.status === "parked" ? <Button title="Remove" variant="danger" label={`Remove ${i.label}`} onPress={() => void outbox.remove(i.id)} /> : null}
          </Row>
        </Card>
      ))}
    </Screen>
  );
}
