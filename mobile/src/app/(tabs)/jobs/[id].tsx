// MOB-03 work order: customer, site, machine and problem; en route; check-in with GPS and a photo; the after-work
// report. Every write goes through the offline queue, so a job still works with no signal (MOB-05).
import * as ImagePicker from "expo-image-picker";
import * as Location from "expo-location";
import { Stack, router, useLocalSearchParams } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { Banner, Button, Card, H2, P, Pill, Row, Screen, Loading } from "@/components/ui";
import { useApi } from "@/lib/useApi";
import { outbox, OutboxItem } from "@/lib/outbox";
import { colors, space } from "@/lib/theme";
import { effectiveStatus, hasQueued, queuedSteps } from "@/features/jobs/queue";
import { outcomeText, queueCheckIn, queueEnRoute, queueReportPhoto, WorkOrderDetail } from "@/features/jobs/api";
import { useOutboxItems } from "@/features/jobs/useOutboxItems";
import { when } from "@/features/jobs/format";

type Note = { tone: "ok" | "info" | "error"; text: string };

export default function JobDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { data, error, loading, stale, reload } = useApi<WorkOrderDetail>(`/service/work-orders/${id}`);
  const queue = useOutboxItems();
  const [note, setNote] = useState<Note | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const steps = queuedSteps(queue, id);
  const prevCount = useRef(steps.length);

  // a queued step has reached the server: fetch the job again so it shows the server's state
  useEffect(() => {
    if (prevCount.current > steps.length) void reload();
    prevCount.current = steps.length;
  }, [steps.length, reload]);

  if (!data && loading) return <Screen><Stack.Screen options={{ headerShown: true, title: "Job" }} /><Loading /></Screen>;
  if (!data) return <Screen><Stack.Screen options={{ headerShown: true, title: "Job" }} /><Banner tone="error">{error || "Job not found"}</Banner></Screen>;

  const status = effectiveStatus(data.status, steps);
  const enRouteQueued = hasQueued(steps, "en_route");
  const checkedIn = !!data.checkin || hasQueued(steps, "check_in");
  const reportFiled = !!data.report || hasQueued(steps, "report");
  const canCheckIn = ["scheduled", "en_route"].includes(status) && !checkedIn;

  const announce = (item: OutboxItem) => setNote(outcomeText(item));

  async function enRoute() {
    setBusy("en_route");
    announce(await queueEnRoute(id));
    setBusy(null);
  }

  async function checkIn() {
    setNote(null);
    setBusy("check_in");
    try {
      const cam = await ImagePicker.requestCameraPermissionsAsync();
      if (!cam.granted) return setNote({ tone: "error", text: "Camera access is needed for the arrival photo. Allow it in Settings." });
      const shot = await ImagePicker.launchCameraAsync({ mediaTypes: ["images"], quality: 0.6 });
      if (shot.canceled || !shot.assets?.[0]) return;
      const loc = await Location.requestForegroundPermissionsAsync();
      if (!loc.granted) return setNote({ tone: "error", text: "Location is needed to check in at the site. Allow it in Settings." });
      const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
      const a = shot.assets[0];
      announce(await queueCheckIn(id, { uri: a.uri, name: a.fileName ?? "arrival.jpg", type: a.mimeType ?? "image/jpeg" },
        { lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy_m: pos.coords.accuracy ?? null }));
    } catch (e) {
      setNote({ tone: "error", text: `Could not check in: ${e instanceof Error ? e.message : "try again"}` });
    } finally {
      setBusy(null);
    }
  }

  async function addPhoto() {
    setNote(null);
    setBusy("photo");
    try {
      const cam = await ImagePicker.requestCameraPermissionsAsync();
      if (!cam.granted) return setNote({ tone: "error", text: "Camera access is needed for report photos." });
      const shot = await ImagePicker.launchCameraAsync({ mediaTypes: ["images"], quality: 0.6 });
      if (shot.canceled || !shot.assets?.[0]) return;
      const a = shot.assets[0];
      announce(await queueReportPhoto(id, { uri: a.uri, name: a.fileName ?? "report.jpg", type: a.mimeType ?? "image/jpeg" }));
    } finally {
      setBusy(null);
    }
  }

  const problem = data.ticket?.subject || data.subject || "Work order";
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ headerShown: true, title: data.number }} />
      {stale ? <Banner tone="warn">You are offline. Showing this job as it was at your last connection.</Banner> : null}
      {note ? <Banner tone={note.tone === "error" ? "error" : note.tone === "ok" ? "ok" : "info"}>{note.text}</Banner> : null}

      <Row style={{ justifyContent: "space-between" }}>
        <Text style={s.number}>{data.number}</Text>
        <Pill value={status} />
      </Row>
      <P muted>{when(data.scheduled_start)}</P>

      <Card>
        <H2>{data.customer?.name || data.customer_name}</H2>
        {data.customer?.address ? <P muted>{data.customer.address}</P> : null}
      </Card>
      <Card>
        <P muted>Machine</P>
        <P style={{ fontWeight: "700" }}>{data.machine?.model || data.model || "Not recorded"}</P>
        {data.serial_no ? <P muted>Serial {data.serial_no}</P> : null}
      </Card>
      <Card>
        <P muted>Problem</P>
        <P style={{ fontWeight: "700" }}>{problem}</P>
        {data.ticket?.number ? <P muted>Ticket {data.ticket.number}</P> : null}
        {data.notes ? <P>{data.notes}</P> : null}
      </Card>

      {queue.length > 0 && steps.length > 0 ? <QueueList steps={steps.map((s) => s.item)} onAction={setNote} /> : null}

      {status === "scheduled" && !enRouteQueued ? (
        <Button title="En route" label="Mark en route to this job" busy={busy === "en_route"} onPress={enRoute} />
      ) : null}
      {canCheckIn ? (
        <Button title="Check in with photo" label="Check in at the site with a photo and location" busy={busy === "check_in"}
          onPress={checkIn} />
      ) : null}
      {status === "on_site" && !reportFiled ? (
        <Button title="File after-work report" label="File the after-work report" onPress={() => router.push(`/jobs/report/${id}`)} />
      ) : null}
      {reportFiled ? (
        <Button title="Add report photo" variant="ghost" label="Add a photo to the report" busy={busy === "photo"} onPress={addPhoto} />
      ) : null}

      {data.report ? (
        <Card>
          <H2>Report {data.report.number}</H2>
          <P>{data.report.fixed ? "Fixed on this visit" : "Not fixed, follow-up needed"} · {data.report.severity}</P>
          <P muted>{data.report.findings}</P>
          <P muted>{data.report.actions}</P>
          {data.report.parts_used?.map((p) => <P key={p.sku} muted>{p.qty} x {p.sku}</P>)}
        </Card>
      ) : null}
      {error && data ? <P muted>{error}</P> : null}
    </Screen>
  );
}

function QueueList({ steps, onAction }: { steps: OutboxItem[]; onAction: (n: Note) => void }) {
  return (
    <Card>
      <H2>Waiting to sync</H2>
      {steps.map((item) => {
        const out = outcomeText(item);
        return (
          <View key={item.id} style={{ gap: space(1) }}>
            <P>{item.label}</P>
            <P style={{ color: item.status === "parked" ? colors.danger : colors.warn }}>
              {item.status === "parked" ? `Refused: ${item.error ?? "the server said no"}` : out.text.replace(`${item.label}: `, "")}
            </P>
            {item.status === "parked" ? (
              <Row>
                <Button title="Try again" variant="ghost" label={`Try ${item.label} again`} onPress={() => outbox.retry(item.id)} />
                <Button title="Remove" variant="danger" label={`Remove ${item.label}`}
                  onPress={async () => { await outbox.remove(item.id); onAction({ tone: "info", text: `${item.label} removed` }); }} />
              </Row>
            ) : null}
          </View>
        );
      })}
    </Card>
  );
}

const s = StyleSheet.create({
  number: { color: colors.blueSoft, fontWeight: "700", fontSize: 18 },
});
