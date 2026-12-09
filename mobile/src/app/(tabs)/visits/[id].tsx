// One visit (MOB-03, MOB-05): check in with location and a photo, notes, optional recording with consent,
// check out, or cancel. Every write goes through the offline outbox, so the screen updates at once and says
// when a change is only saved on this phone.
import { Stack, useLocalSearchParams } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { Platform, Pressable, Text, View } from "react-native";
import { useAudioRecorder, useAudioRecorderState, RecordingPresets, requestRecordingPermissionsAsync, setAudioModeAsync } from "expo-audio";
import { Banner, Button, Card, Empty, Field, H1, H2, P, Pill, Row, Screen } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { outbox, OutboxItem } from "@/lib/outbox";
import { colors, radius, space } from "@/lib/theme";
import { useApi } from "@/lib/useApi";
import { CaptureError, currentPosition, takePhoto } from "@/features/field/capture";
import { noticeFor, Notice } from "@/features/field/notices";
import { OfflineNote } from "@/features/home/components";
import { usePending } from "@/features/field/pending";
import { formatWhen, overlayVisit, siteNote, STATUS_LABEL, validateCancelReason, validateNotes, Visit, visitGroup } from "@/features/field/visit";

// Dark header like the other tabs (the native default is white)
const headerTheme = { headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text, headerTitleStyle: { fontWeight: "700" as const } };

export default function VisitDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { can } = useAuth();
  const visit = useApi<Visit & { minutes?: { summary?: string } | null }>(`/field/visits/${id}`);
  const group = visitGroup(id);
  const pending = usePending((i: OutboxItem) => i.group === group, () => { void visit.reload(); });
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [notes, setNotes] = useState("");
  const [notesError, setNotesError] = useState<string | null>(null);
  const [cancelReason, setCancelReason] = useState("");
  const [cancelError, setCancelError] = useState<string | null>(null);
  const [consent, setConsent] = useState(false);
  const notesTouched = useRef(false);

  const v = visit.data ? { ...visit.data, ...overlayVisit(visit.data, pending) } : null;
  const canEdit = can("field", "edit");

  // Start the editor with the saved notes, but never overwrite what the rep is typing.
  useEffect(() => {
    if (!notesTouched.current && visit.data?.notes) setNotes(visit.data.notes);
  }, [visit.data?.notes]);

  // The recorder: stopped if the screen goes away mid-recording.
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const rec = useAudioRecorderState(recorder, 500);
  useEffect(() => () => { if (recorder.isRecording) void recorder.stop().catch(() => undefined); }, [recorder]);

  const name = visit.data?.customer_name ?? "customer";

  async function send(label: string, path: string, opts: { json?: unknown; form?: Record<string, any> } = {}, sentText = "Saved") {
    const item = await outbox.submit({ label, group, path, ...opts });
    // Saved-offline wording already shows in the pending banner, so only the outcome that is not there goes here
    setNotice(item.status === "waiting" || item.status === "sending" ? null : noticeFor(item, sentText));
    return item;
  }

  async function checkIn() {
    setNotice(null);
    try {
      setBusy("Getting your position…");
      const pos = await currentPosition();
      setBusy("Opening the camera…");
      const photo = await takePhoto("check-in");
      if (!photo) { setNotice({ tone: "warn", text: "A photo of the site is needed to check in." }); return; }
      setBusy("Checking in…");
      await send(`Check in at ${name}`, `/field/visits/${id}/check-in`, {
        form: { photo, lat: pos.lat, lng: pos.lng, accuracy_m: pos.accuracy_m ?? undefined },
      }, "Checked in");
    } catch (e) {
      setNotice({ tone: "error", text: e instanceof Error ? e.message : "Could not check in" });
    } finally {
      setBusy(null);
    }
  }

  async function saveNotes() {
    const err = validateNotes(notes);
    setNotesError(err);
    if (err) return;
    notesTouched.current = true;
    await send(`Notes for ${name}`, `/field/visits/${id}/notes`, { json: { notes: notes.trim() } });
  }

  async function startRecording() {
    setNotice(null);
    const perm = await requestRecordingPermissionsAsync();
    if (!perm.granted) { setNotice({ tone: "error", text: "Microphone is off for JB Elite. Turn it on in Settings to record." }); return; }
    try {
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
    } catch {
      setNotice({ tone: "error", text: "Could not start the recording. Try again." });
    }
  }

  async function stopRecording() {
    try {
      await recorder.stop();
      await setAudioModeAsync({ playsInSilentMode: true, allowsRecording: false });
    } catch { /* stopping an already stopped recorder is harmless */ }
    const uri = recorder.uri;
    if (!uri) { setNotice({ tone: "error", text: "The recording was empty. Try again." }); return; }
    const native = Platform.OS !== "web";
    await send(`Recording for ${name}`, `/field/visits/${id}/recording`, {
      form: { audio: { uri, name: native ? "meeting.m4a" : "meeting.webm", type: native ? "audio/m4a" : "audio/webm" }, consent: "true" },
    });
  }

  async function checkOut() {
    setNotice(null);
    await send(`Check out of ${name}`, `/field/visits/${id}/check-out`, {}, "Checked out");
  }

  async function cancelVisit() {
    const err = validateCancelReason(cancelReason);
    setCancelError(err);
    if (err) return;
    await send(`Cancel visit to ${name}`, `/field/visits/${id}/cancel`, { json: { reason: cancelReason.trim() } });
  }

  if (!can("field")) return <Screen><Empty>Visits are for sales reps and managers.</Empty></Screen>;
  if (visit.error && !visit.data) return <Screen><Banner tone="error">{`Could not open this visit: ${visit.error}`}</Banner></Screen>;
  if (!v) return <Screen refreshing={visit.loading}><P muted>Loading visit…</P></Screen>;

  const status = v.status;
  const isCheckedIn = status === "checked_in" || status === "completed";
  const site = siteNote(v.checkin ?? null);
  const inFlight = pending.filter((p) => p.status !== "parked");
  const parked = pending.filter((p) => p.status === "parked");
  const recordingDone = v.minutes_status === "confirmed";

  return (
    <>
      <Stack.Screen options={{ headerShown: true, title: "Visit", headerBackTitle: "Visits", ...headerTheme }} />
      <Screen refreshing={visit.loading} onRefresh={() => void visit.reload()}>
        <H1>{v.customer_name}</H1>
        <Row style={{ flexWrap: "wrap" }}>
          <P muted>{v.number ?? ""}</P>
          <Pill value={STATUS_LABEL[status] ?? status} />
        </Row>
        <P muted>{`Planned ${formatWhen(v.planned_at)}`}</P>
        <OfflineNote offline={v.checkin?.offline ?? v.offline} />
        {v.purpose ? <P>{v.purpose}</P> : null}

        {visit.stale ? <Banner tone="warn">Offline. Showing this visit as it was at your last sync.</Banner> : null}
        {inFlight.map((p) => (
          <Banner key={p.id} tone="warn">{`${p.label}: Saved offline, will sync`}</Banner>
        ))}
        {parked.map((p) => (
          <Card key={p.id} style={{ borderColor: colors.danger }}>
            <P style={{ color: colors.danger, fontWeight: "700" }}>{`${p.label} was not accepted`}</P>
            <P>{p.error || "The server refused this change."}</P>
            <Row style={{ flexWrap: "wrap" }}>
              {p.conflict ? null : <Button title="Try again" variant="ghost" onPress={() => void outbox.retry(p.id)} />}
              <Button title="Remove" variant="danger" onPress={() => void outbox.remove(p.id)} />
            </Row>
          </Card>
        ))}
        {notice ? <Banner tone={notice.tone}>{notice.text}</Banner> : null}

        {site ? <Banner tone={site.tone}>{site.text}</Banner> : null}
        {v.checkin?.accuracy_m != null ? <P muted>{`Check-in accuracy about ${Math.round(v.checkin.accuracy_m)} m`}</P> : null}

        {status === "planned" && canEdit ? (
          <Card>
            <H2>Check in</H2>
            <P muted>Uses your location and asks for a photo of the site.</P>
            <Button title="Check in" busy={!!busy} label="Check in at this visit" onPress={() => void checkIn()} />
            {busy ? <P muted>{busy}</P> : null}
          </Card>
        ) : null}

        {isCheckedIn ? (
          <Card>
            <H2>Notes</H2>
            {v.notes ? <P muted>{`Saved: ${v.notes.length > 140 ? `${v.notes.slice(0, 140)}…` : v.notes}`}</P> : <P muted>No notes yet.</P>}
            {canEdit && status === "checked_in" ? (
              <>
                <Field label="Meeting notes" multiline value={notes} error={notesError}
                  onChangeText={(t) => { notesTouched.current = true; setNotes(t); if (notesError) setNotesError(null); }}
                  placeholder="What did the customer say, what do they need next?" hint="Saved offline if there is no connection." />
                <Button title="Save notes" onPress={() => void saveNotes()} />
              </>
            ) : null}
          </Card>
        ) : null}

        {isCheckedIn && canEdit && !recordingDone ? (
          <Card>
            <H2>Record meeting</H2>
            <Pressable accessibilityRole="switch" accessibilityLabel="The customer agreed to recording"
              accessibilityState={{ checked: consent, disabled: rec.isRecording }} disabled={rec.isRecording}
              onPress={() => setConsent((c) => !c)}
              style={{ flexDirection: "row", alignItems: "center", gap: space(3), minHeight: 48 }}>
              <View style={{ width: 26, height: 26, borderRadius: 6, borderWidth: 2, borderColor: consent ? colors.blue : colors.border,
                backgroundColor: consent ? colors.blue : "transparent", alignItems: "center", justifyContent: "center" }}>
                {consent ? <Text style={{ color: "#0A0A0B", fontWeight: "900" }}>✓</Text> : null}
              </View>
              <Text style={{ color: colors.text, fontSize: 15, flex: 1 }}>The customer agreed to recording</Text>
            </Pressable>
            <P muted>Only record when the customer has agreed. The audio is transcribed into draft minutes.</P>
            {rec.isRecording ? (
              <Button title={`Stop and upload (${Math.round((rec.durationMillis ?? 0) / 1000)}s)`} variant="danger" label="Stop recording and upload" onPress={() => void stopRecording()} />
            ) : (
              <Button title="Start recording" disabled={!consent} label="Start recording" onPress={() => void startRecording()} />
            )}
            {!consent ? <P muted>Tick the box above to enable recording.</P> : null}
            {v.recordingQueued ? <P muted>A recording is waiting to upload.</P> : null}
          </Card>
        ) : null}

        {v.minutes?.summary ? (
          <Card>
            <H2>Summary (AI draft)</H2>
            <P>{v.minutes.summary}</P>
          </Card>
        ) : null}

        {status === "checked_in" && canEdit ? (
          <Button title="Check out" busy={!!busy} onPress={() => void checkOut()} />
        ) : null}

        {status === "planned" && canEdit ? (
          <Card>
            <H2>Cancel visit</H2>
            <Field label="Reason for cancelling" value={cancelReason} error={cancelError}
              onChangeText={(t) => { setCancelReason(t); if (cancelError) setCancelError(null); }} placeholder="For example, customer on leave" />
            <Button title="Cancel visit" variant="danger" disabled={cancelReason.trim().length < 3} onPress={() => void cancelVisit()} />
          </Card>
        ) : null}

        {status === "cancelled" && v.cancel_reason ? <P muted>{`Cancelled: ${v.cancel_reason}`}</P> : null}
      </Screen>
    </>
  );
}
