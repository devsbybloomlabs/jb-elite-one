// P11 Home pieces for the phone (Squadzip reference): clock-in band, tiles, today's itinerary, composer and story cards.
// Surfaces are a tone step (colors.card on colors.bg) with no outlines, one accent (JB blue) and three type sizes.
import { useState } from "react";
import { Image, Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { router } from "expo-router";
import { API } from "@/lib/config";
import { getMediaToken, get } from "@/lib/api";
import { outbox, type OutboxItem } from "@/lib/outbox";
import { useOutboxItems } from "@/features/jobs/useOutboxItems";
import { colors, space } from "@/lib/theme";
import { currentPosition, lastKnown, takePhoto } from "@/features/field/capture";
import type { FilePart } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { noticeFor, type Notice } from "@/features/field/notices";
import { openEod, shouldNudgePlan, submitQueued, localISO, type Eod } from "@/features/itinerary/plan";
import { applyPendingClock, applyPendingItinerary, offlineNote, WAITING, type OfflineInfo } from "./offline";
import { hashQuery, hhmm, initials, insertTag, timeAgo, verb, visibleTags, whereLine, type Post } from "./feed";

export function Avatar({ name, size = 40 }: { name?: string | null; size?: number }) {
  return (
    <View accessibilityElementsHidden importantForAccessibility="no"
      style={{ width: size, height: size, borderRadius: size / 2, backgroundColor: "#202024", alignItems: "center", justifyContent: "center" }}>
      <Text style={{ color: colors.text, fontWeight: "700", fontSize: size * 0.36 }}>{initials(name)}</Text>
    </View>
  );
}

export type Tiles = { open_tasks: number; deals: number; stale_deals: number; stale_deal_days: number; approvals: number };

export function TileBand({ tiles, canSales }: { tiles: Tiles; canSales: boolean }) {
  const list = [
    { n: tiles.open_tasks, label: tiles.open_tasks === 1 ? "Unfinished task" : "Unfinished tasks" },
    canSales ? { n: tiles.stale_deals, label: `Deals not updated in ${tiles.stale_deal_days} days` } : null,
    { n: tiles.approvals, label: "Approvals waiting", to: "/approvals" as const },
  ].filter(Boolean) as { n: number; label: string; to?: "/approvals" }[];
  return (
    <View style={st.tiles}>
      {list.map((t) => {
        const body = (
          <>
            <Text style={st.big}>{t.n}</Text>
            <Text style={st.meta}>{t.label}</Text>
          </>
        );
        return t.to ? (
          <Pressable key={t.label} accessibilityRole="button" accessibilityLabel={`${t.n} ${t.label}`} onPress={() => router.push(t.to!)}
            style={({ pressed }) => [st.tile, pressed && { opacity: 0.7 }]}>{body}</Pressable>
        ) : <View key={t.label} style={st.tile} accessible accessibilityLabel={`${t.n} ${t.label}`}>{body}</View>;
      })}
    </View>
  );
}

export type Clock = { has_employee: boolean; time_in?: string | null; time_out?: string | null; status?: string | null;
  photo_required?: boolean; geo?: { lat: number; lng: number; accuracy_m?: number | null } | null;
  privacy?: { version: string; text: string; accepted: boolean }; offline?: OfflineInfo };

/** P23: what /hr/me/clock adds on top of the Home clock (SOP rules for this person). */
type ClockRules = { photo_required_out?: boolean; itinerary_first?: "nudge" | "off"; eod_check?: boolean; itinerary?: { submitted_at?: string | null } };

/** The small "Sent offline, delivered 11:40 AM" line under a record that arrived late (P20). Nothing for a live one. */
export function OfflineNote({ offline }: { offline?: OfflineInfo }) {
  const text = offlineNote(offline);
  return text ? <Text style={st.meta} accessibilityLabel={text}>{text}</Text> : null;
}

/** The "Waiting to send" chip for work that is still on this phone. */
export function WaitingChip() {
  return <Text style={[st.meta, { color: colors.warn, fontWeight: "700" }]}>{WAITING}</Text>;
}

/** Clock in or out with the phone's position; goes through the offline queue so it is never lost. Before clock-in it
 *  nudges to plan the day (SOP step 1); before clock-out it shows what is still open (end-of-day check). */
export function ClockBand({ clock: served, onDone }: { clock: Clock; onDone: () => void }) {
  const queued = useOutboxItems();
  const { clock, waiting } = applyPendingClock(served, queued); // a queued clock-in or clock-out shows at once
  const rules = useApi<ClockRules>("/hr/me/clock");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [photo, setPhoto] = useState<FilePart | null>(null);
  const [ask, setAsk] = useState<"plan" | "eod" | null>(null);
  const [eod, setEod] = useState<Eod | null>(null);
  if (!clock.has_employee) return null;
  const inNow = !!clock.time_in && !clock.time_out;
  const needPhoto = !inNow && !!clock.photo_required;
  const needPhotoOut = inNow && !!rules.data?.photo_required_out;
  const act = async (action: "in" | "out", eodSeen = false) => {
    setBusy(true);
    setNotice(null);
    setAsk(null);
    let shot = photo;
    if ((action === "in" ? needPhoto : needPhotoOut) && !shot) {
      try { shot = await takePhoto(action === "in" ? "clock-in" : "clock-out", true); } catch (e) { setNotice({ tone: "error", text: (e as Error).message }); }
      if (!shot) { setBusy(false); setNotice((n) => n || { tone: "warn", text: `Take a photo to clock ${action}.` }); return; }
      setPhoto(shot);
    }
    let g: { lat?: number; lng?: number; accuracy_m?: number | null } = {};
    const approx = await lastKnown();  // shown first, kept if the exact fix never comes (P13b)
    try { g = await currentPosition(); } catch { /* the server says if location is required */ }
    const form: Record<string, string | number | FilePart> = { action, via: Platform.OS, captured_at: new Date().toISOString() };
    if (clock.privacy?.version) form.privacy_ack = clock.privacy.version;  // the notice is shown on this card
    if (approx) { form.approx_lat = approx.lat; form.approx_lng = approx.lng; if (approx.accuracy_m != null) form.approx_accuracy_m = Math.round(approx.accuracy_m); }
    form.source = g.lat != null ? "gps" : approx ? "last_known" : "gps";
    if (g.lat != null && g.lng != null) { form.lat = g.lat; form.lng = g.lng; if (g.accuracy_m != null) form.accuracy_m = Math.round(g.accuracy_m); }
    if (shot) { form.photo = shot; form.photo_source = "app"; }  // the server stamps name, time and place on it; never stamp here
    if (eodSeen) form.eod_seen = "true";
    try {
      const item = await outbox.submit({ label: action === "in" ? "Clock in" : "Clock out", path: "/hr/me/clock", form });
      if (item.status !== "parked") setPhoto(null);
      setNotice(noticeFor(item, action === "in" ? "Clocked in" : "Clocked out"));
      if (item.status === "sent") { onDone(); void rules.reload(); }
    } finally { setBusy(false); }
  };
  const press = async () => {
    if (!inNow) {
      if (shouldNudgePlan(rules.data?.itinerary_first, rules.data?.itinerary?.submitted_at, submitQueued(queued, localISO()))) { setAsk("plan"); return; }
      return act("in");
    }
    if (rules.data?.eod_check) {
      setBusy(true);
      let list: Eod | null = null;
      try { list = await get<Eod>("/itinerary/eod"); } catch { /* offline: clock out without the list */ }
      setBusy(false);
      const open = openEod(list);
      if (list && open.length) { setEod(list); setAsk("eod"); return; }
      return act("out", !!list?.enabled);
    }
    return act("out");
  };
  const acc = clock.geo?.accuracy_m != null ? Math.round(clock.geo.accuracy_m) : null;
  return (
    <View style={st.card} accessibilityLabel="Attendance">
      <Text style={st.h}>Attendance</Text>
      <Text style={[st.big, { marginTop: space(2) }]}>{clock.time_in ? hhmm(clock.time_out || clock.time_in) : "Not clocked in"}</Text>
      <Text style={st.meta}>{clock.status === "leave" ? "You are on leave today" : clock.time_out ? `Clocked out. In at ${hhmm(clock.time_in)}` : clock.time_in ? "Clocked in" : "Clock in to start your day"}</Text>
      {waiting ? <WaitingChip /> : <OfflineNote offline={clock.offline} />}
      {acc != null ? <Text style={[st.meta, acc > 150 && { color: colors.warn }]}>{`Location accuracy ${acc} m`}</Text> : null}
      <Text style={st.meta}>Your location is saved with each clock-in. You, HR and management can see it; your colleagues cannot.</Text>
      {clock.privacy && !clock.privacy.accepted ? (
        <Text style={st.meta} accessibilityLabel="Privacy notice">{`${clock.privacy.text} By clocking in you accept this notice.`}</Text>
      ) : null}
      {ask === "plan" ? (
        <View style={{ gap: space(2) }} accessibilityLabel="Plan your day first">
          <Text style={[st.body, { fontWeight: "700" }]}>Plan your day first</Text>
          <Text style={st.meta}>Your itinerary for today is not submitted yet. It takes a minute and your manager sees it.</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="Plan my day" onPress={() => { setAsk(null); router.push("/itinerary"); }}
            style={[st.pill, { backgroundColor: colors.blue }]}><Text style={[st.pillText, { color: "#0A0A0B" }]}>Plan my day</Text></Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel="Clock in anyway" disabled={busy} onPress={() => void act("in")}
            style={[st.pill, { backgroundColor: "#202024" }]}><Text style={[st.pillText, { color: colors.text }]}>Clock in anyway</Text></Pressable>
        </View>
      ) : ask === "eod" && eod ? (
        <View style={{ gap: space(2) }} accessibilityLabel="End of day check">
          <Text style={[st.body, { fontWeight: "700" }]}>Before you clock out</Text>
          {openEod(eod).map((it) => (
            <View key={it.key} style={{ gap: 2 }}>
              <Text style={st.body}>{it.label}{it.count ? `  (${it.count})` : ""}</Text>
              {it.detail ? <Text style={st.meta}>{it.detail}</Text> : null}
              {(it.items || []).slice(0, 3).map((x) => <Text key={x.id} style={st.meta} numberOfLines={1}>{`- ${x.title}`}</Text>)}
            </View>
          ))}
          <Pressable accessibilityRole="button" accessibilityLabel="Clock out" disabled={busy} onPress={() => void act("out", true)}
            style={[st.pill, { backgroundColor: "#202024" }]}><Text style={[st.pillText, { color: colors.text }]}>Clock out</Text></Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel="Not yet" onPress={() => setAsk(null)}
            style={[st.pill, { backgroundColor: colors.blue }]}><Text style={[st.pillText, { color: "#0A0A0B" }]}>Not yet</Text></Pressable>
        </View>
      ) : !clock.time_out && clock.status !== "leave" ? (
        <Pressable accessibilityRole="button" accessibilityLabel={inNow ? "Clock out" : "Clock in"} disabled={busy} onPress={() => void press()}
          style={({ pressed }) => [st.pill, inNow ? { backgroundColor: "#202024" } : { backgroundColor: colors.blue }, (pressed || busy) && { opacity: 0.7 }]}>
          <Text style={[st.pillText, { color: inNow ? colors.text : "#0A0A0B" }]}>{busy ? "Saving" : inNow ? (needPhotoOut ? "Clock out with photo" : "Clock out") : needPhoto ? "Clock in with photo" : "Clock in"}</Text>
        </Pressable>
      ) : null}
      {notice ? <Text style={[st.meta, { color: notice.tone === "error" ? colors.danger : notice.tone === "warn" ? colors.warn : colors.ok }]}>{notice.text}</Text> : null}
    </View>
  );
}

export type Stop = { type: string; id: string; title: string; at?: string | null; done: boolean; kind?: string; kind_label?: string; status?: string };

export function Itinerary({ items: served, done: servedDone }: { items: Stop[]; done: number }) {
  const queued = useOutboxItems();
  const { stops: items, done: nowDone, waiting } = applyPendingItinerary(served, queued); // finished while offline: ticked at once
  const done = Math.max(servedDone, nowDone);
  const [all, setAll] = useState(false);
  const shown = all ? items : items.slice(0, 6);
  const tick = (it: Stop) => {  // an itinerary entry (not a visit or task) is ticked here; the change goes through the outbox
    void outbox.submit({ label: `${it.done ? "Reopen" : "Done"}: ${it.title}`.slice(0, 60), group: `itinerary:${localISO()}`,
      path: `/itinerary/${encodeURIComponent(it.id)}/status`, json: { status: it.done ? "planned" : "done" } });
  };
  const press = (it: Stop) => {
    if (it.type === "visit") router.push(`/visits/${it.id}`);
    else if (it.type === "entry") tick(it);
  };
  return (
    <View style={st.card} accessibilityLabel="Today">
      <Text style={st.h}>{`Today  `}<Text style={st.meta}>{items.length ? `${done} of ${items.length} done` : ""}</Text></Text>
      {!items.length ? <Text style={st.meta}>No visits or tasks due today.</Text> : null}
      {shown.map((it) => {
        const kind = it.kind_label || (it.type === "visit" ? "Visit" : "Task");
        return (
          <Pressable key={`${it.type}-${it.id}`} accessibilityRole={it.type === "entry" ? "checkbox" : "button"}
            accessibilityState={it.type === "entry" ? { checked: it.done } : undefined}
            accessibilityLabel={`${kind}: ${it.title}${it.done ? ", done" : ""}`}
            onPress={() => press(it)} style={st.stop}>
            <View style={[st.dot, it.done && { backgroundColor: colors.blue, borderColor: colors.blue }]} />
            <View style={{ flex: 1 }}>
              <Text style={[st.body, it.done && { color: colors.muted, textDecorationLine: "line-through" }]} numberOfLines={2}>{it.title}</Text>
              <Text style={st.meta}>{`${kind}${it.at ? ` · ${hhmm(it.at)}` : ""}${waiting.has(`${it.type}-${it.id}`) ? ` · ${WAITING}` : ""}`}</Text>
            </View>
          </Pressable>
        );
      })}
      {items.length > 6 ? (
        <Pressable accessibilityRole="button" onPress={() => setAll((a) => !a)} style={{ minHeight: 44, justifyContent: "center" }}>
          <Text style={[st.meta, { fontWeight: "700", color: colors.text }]}>{all ? "Show less" : `Show all ${items.length}`}</Text>
        </Pressable>
      ) : null}
      <Pressable accessibilityRole="button" accessibilityLabel="Open itinerary" onPress={() => router.push("/itinerary")} style={{ minHeight: 44, justifyContent: "center" }}>
        <Text style={[st.meta, { fontWeight: "700", color: colors.blueSoft }]}>Plan and edit your itinerary</Text>
      </Pressable>
    </View>
  );
}

const SUGGEST = ["Phone_call", "Face_to_face", "Meeting", "Email", "Viber_call", "Sales_Activity", "Proposal_sent", "New_lead"];

type Field = { key: string; type: string; label: string; long?: boolean; options?: { label: string; tag: string }[] };
type Template = { key: string; label: string; fields: Field[] };

/** "What did you do?" for the phone, with the two-minute report templates and a photo. Posts through the offline
 *  queue, so a report written with no signal still goes. */
/** The Home shortcut row, in Squadzip's words (web Home has the same): Itinerary, Event, Expense Report. Templates are the
 *  chips in the composer above; there is no Task screen in the app yet. */
export function Shortcuts({ canField, canExpenses }: { canField: boolean; canExpenses: boolean }) {
  const items: { label: string; to: string }[] = [
    { label: "Itinerary", to: "/itinerary" },
    ...(canField ? [{ label: "Event", to: "/visits" }] : []),
    ...(canExpenses ? [{ label: "Expense Report", to: "/expenses/new" }] : []),
  ];
  return (
    <View style={st.chips} accessibilityLabel="Shortcuts">
      {items.map((i) => (
        <Pressable key={i.label} accessibilityRole="link" accessibilityLabel={i.label} onPress={() => router.push(i.to as never)}
          style={{ minHeight: 44, justifyContent: "center", paddingHorizontal: space(3) }}>
          <Text style={{ color: colors.blue, fontWeight: "700", fontSize: 15 }}>{i.label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

export function Composer({ name, onPosted }: { name?: string; onPosted: () => void }) {
  const tpls = useApi<{ items: Template[] }>("/activity/templates");
  const [text, setText] = useState("");
  const [tplKey, setTplKey] = useState<string | null>(null);
  const [answers, setAnswers] = useState<Record<string, string | string[]>>({});
  const [photo, setPhoto] = useState<FilePart | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const tpl = (tpls.data?.items || []).find((t) => t.key === tplKey) || null;
  const q = hashQuery(text);
  const suggestions = q === null ? [] : SUGGEST.filter((t) => t.toLowerCase().startsWith(q.toLowerCase())).slice(0, 4);
  const filled = !!text.trim() || !!photo || Object.values(answers).some((v) => (Array.isArray(v) ? v.length : String(v).trim()));
  const toggle = (k: string, tag: string) => setAnswers((a) => {
    const cur = (a[k] as string[]) || [];
    return { ...a, [k]: cur.includes(tag) ? cur.filter((x) => x !== tag) : [...cur, tag] };
  });
  const addPhoto = async () => {
    try { const f = await takePhoto("story"); if (f) setPhoto(f); } catch (e) { setNotice({ tone: "error", text: (e as Error).message }); }
  };
  const post = async () => {
    if (!filled) return;
    setBusy(true);
    setNotice(null);
    const form: Record<string, string | number | FilePart> = { via: Platform.OS };
    if (text.trim()) form.body = text.trim();
    if (tpl) { form.template_key = tpl.key; form.answers = JSON.stringify(answers); }
    if (photo) form.photos = photo;
    try {
      const g = await currentPosition();
      form.lat = g.lat; form.lng = g.lng; if (g.accuracy_m != null) form.accuracy_m = Math.round(g.accuracy_m);
    } catch { /* a story never waits on GPS */ }
    try {
      const item = await outbox.submit({ label: `${tpl ? tpl.label : "Story"}: ${text.trim().slice(0, 40)}`, path: "/activity/stories", form });
      setNotice(noticeFor(item, "Posted"));
      if (item.status !== "parked") { setText(""); setAnswers({}); setTplKey(null); setPhoto(null); }
      if (item.status === "sent") onPosted();
    } finally { setBusy(false); }
  };
  return (
    <View style={st.card}>
      <View style={st.chips} accessibilityLabel="Report templates">
        {(tpls.data?.items || []).map((t) => (
          <Pressable key={t.key} accessibilityRole="button" accessibilityState={{ selected: tplKey === t.key }} accessibilityLabel={`Report: ${t.label}`}
            onPress={() => { setTplKey(tplKey === t.key ? null : t.key); setAnswers({}); }}
            style={[st.chip, tplKey === t.key && { backgroundColor: colors.blue }]}>
            <Text style={[st.chipText, tplKey === t.key && { color: "#0A0A0B", fontWeight: "700" }]}>{t.label}</Text>
          </Pressable>
        ))}
      </View>
      {tpl ? tpl.fields.filter((f) => f.type !== "company").map((f) => (
        <View key={f.key} style={{ gap: space(1) }}>
          <Text style={st.meta}>{f.label}</Text>
          {f.type === "checkbox_group" ? (
            <View style={st.chips}>
              {(f.options || []).map((o) => {
                const on = ((answers[f.key] as string[]) || []).includes(o.tag);
                return (
                  <Pressable key={o.tag} accessibilityRole="checkbox" accessibilityState={{ checked: on }} accessibilityLabel={o.label}
                    onPress={() => toggle(f.key, o.tag)} style={[st.chip, on && { backgroundColor: colors.blue }]}>
                    <Text style={[st.chipText, on && { color: "#0A0A0B", fontWeight: "700" }]}>{o.label}</Text>
                  </Pressable>
                );
              })}
            </View>
          ) : (
            <TextInput value={(answers[f.key] as string) || ""} onChangeText={(v) => setAnswers((a) => ({ ...a, [f.key]: v }))}
              accessibilityLabel={f.label} aria-label={f.label} multiline={!!f.long} placeholderTextColor={colors.muted}
              style={[st.field, f.long && { minHeight: 88, textAlignVertical: "top" }]} />
          )}
        </View>
      )) : null}
      <View style={{ flexDirection: "row", gap: space(3) }}>
        <Avatar name={name} size={36} />
        <TextInput value={text} onChangeText={setText} placeholder={tpl ? "Add a note (optional)" : "What did you do? Type # to add a tag"}
          placeholderTextColor={colors.muted} accessibilityLabel="What's happening?" aria-label="What's happening?" multiline style={st.input} />
      </View>
      {suggestions.length ? (
        <View style={st.chips}>
          {suggestions.map((t) => (
            <Pressable key={t} accessibilityRole="button" accessibilityLabel={`Tag ${t}`} onPress={() => setText(insertTag(text, t))} style={st.chip}>
              <Text style={st.chipText}>{`#${t}`}</Text>
            </Pressable>
          ))}
        </View>
      ) : null}
      <View style={{ flexDirection: "row", alignItems: "center", gap: space(3) }}>
        <Pressable accessibilityRole="button" accessibilityLabel={photo ? "Remove photo" : "Add photo"} onPress={() => (photo ? setPhoto(null) : addPhoto())}
          style={[st.chip, { minHeight: 44 }]}>
          <Text style={st.chipText}>{photo ? "Photo added · remove" : "Add photo"}</Text>
        </Pressable>
        <View style={{ flex: 1 }} />
        <Pressable accessibilityRole="button" accessibilityLabel="Post" disabled={busy || !filled} onPress={post}
          style={({ pressed }) => [st.pill, { backgroundColor: colors.blue, marginTop: 0, paddingHorizontal: space(6) }, (pressed || busy || !filled) && { opacity: 0.5 }]}>
          <Text style={[st.pillText, { color: "#0A0A0B" }]}>{busy ? "Posting" : "Post"}</Text>
        </Pressable>
      </View>
      {notice ? <Text style={[st.meta, { color: notice.tone === "error" ? colors.danger : notice.tone === "warn" ? colors.warn : colors.ok }]}>{notice.text}</Text> : null}
    </View>
  );
}

type Person = { id: string; name: string; state: "online" | "clocked_in" | "away" | "offline"; time_in?: string | null;
  accuracy_m?: number | null };
const STATE: Record<Person["state"], string> = { online: "Online", clocked_in: "Clocked in", away: "Away", offline: "Offline" };
const STATE_DOT: Record<Person["state"], string> = { online: colors.ok, clocked_in: colors.blue, away: colors.warn, offline: "#3A3A40" };

/** Who in my department is online or clocked in today (P11.1). */
export function WhosIn() {
  const { data } = useApi<{ items: Person[]; counts: { people: number; online: number; clocked_in: number } }>("/activity/presence");
  const [all, setAll] = useState(false);
  if (!data?.items?.length) return null;
  const items = all ? data.items : data.items.slice(0, 6);
  return (
    <View style={st.card} accessibilityLabel="Who's in today">
      <Text style={st.h}>{"Who's in today  "}<Text style={st.meta}>{`${data.counts.clocked_in} of ${data.counts.people} clocked in`}</Text></Text>
      {items.map((p) => (
        <View key={p.id} style={[st.stop, { alignItems: "center" }]}>
          <View>
            <Avatar name={p.name} size={32} />
            <View style={{ position: "absolute", right: -1, bottom: -1, width: 11, height: 11, borderRadius: 6, backgroundColor: STATE_DOT[p.state], borderWidth: 2, borderColor: colors.card }} />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={st.body} numberOfLines={1}>{p.name}</Text>
            <Text style={st.meta}>{`${STATE[p.state]}${p.time_in ? ` · in at ${hhmm(p.time_in)}` : ""}${p.accuracy_m != null ? ` · ${Math.round(p.accuracy_m)} m` : ""}`}</Text>
          </View>
        </View>
      ))}
      {data.items.length > 6 ? (
        <Pressable accessibilityRole="button" onPress={() => setAll((a) => !a)} style={{ minHeight: 44, justifyContent: "center" }}>
          <Text style={[st.meta, { fontWeight: "700", color: colors.text }]}>{all ? "Show less" : `Show all ${data.items.length}`}</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

export function StoryCard({ post, queued }: { post: Post; queued?: OutboxItem }) {
  const where = whereLine(post.geo ?? null);
  const v = verb(post.kind);
  const img = (post.attachments || []).find((a) => (a.content_type || "").startsWith("image/"));
  const tags = visibleTags(post);
  return (
    <View style={st.card} accessibilityLabel={`${post.actor.name} ${v}`}>
      <View style={{ flexDirection: "row", gap: space(3) }}>
        <Avatar name={post.actor.name} />
        <View style={{ flex: 1 }}>
          <Text style={st.body}><Text style={{ fontWeight: "700" }}>{post.actor.name}</Text>{v ? <Text style={{ color: colors.muted }}>{` ${v}`}</Text> : null}</Text>
          <Text style={st.meta}>{[post.actor.role, post.actor.department].filter(Boolean).join(", ")}</Text>
          {where ? <Text style={[st.meta, where.vague && { color: colors.warn }]} numberOfLines={1}>{where.text}</Text> : null}
        </View>
        <Text style={st.meta}>{`${post.visibility === "private" ? "Private · " : post.visibility === "team" ? "Team · " : ""}${timeAgo(post.at)}`}</Text>
      </View>
      {queued ? <WaitingChip /> : <OfflineNote offline={post.offline} />}
      {queued?.status === "parked" ? (
        <View style={{ gap: space(1) }}>
          <Text style={[st.meta, { color: colors.danger }]}>{queued.error || "The server did not accept this."}</Text>
          <View style={{ flexDirection: "row", gap: space(3) }}>
            {queued.conflict ? null : (
              <Pressable accessibilityRole="button" accessibilityLabel="Try sending again" onPress={() => void outbox.retry(queued.id)} style={st.chip}>
                <Text style={st.chipText}>Retry</Text>
              </Pressable>
            )}
            <Pressable accessibilityRole="button" accessibilityLabel="Remove this post" onPress={() => void outbox.remove(queued.id)} style={st.chip}>
              <Text style={st.chipText}>Remove</Text>
            </Pressable>
          </View>
        </View>
      ) : null}
      {post.title ? <Text style={[st.body, { fontWeight: "700", fontSize: 16 }]}>{post.title}</Text> : null}
      {post.body ? <Text style={st.body}>{post.body}</Text> : null}
      {(post.report?.fields || []).map((f) => (
        <View key={f.key} style={{ gap: 2 }}>
          <Text style={st.meta}>{f.label}</Text>
          <Text style={st.body}>{Array.isArray(f.value) ? f.value.join(", ") : f.value}</Text>
        </View>
      ))}
      {img ? (
        <Image accessibilityLabel={img.name || "Photo"} source={{ uri: `${API}/activity/files/${post.id}/${img.id}?token=${encodeURIComponent(getMediaToken())}` }}
          style={{ width: "100%", aspectRatio: 4 / 3, borderRadius: 12, backgroundColor: "#000" }} resizeMode="cover" />
      ) : null}
      {tags.length ? (
        <Text style={[st.meta, { color: colors.blueSoft }]}>{tags.map((t) => (t.type === "activity" ? `#${t.label}` : t.label)).join("   ")}</Text>
      ) : null}
      {post.comment_count ? <Text style={st.meta}>{`${post.comment_count} comment${post.comment_count === 1 ? "" : "s"}`}</Text> : null}
    </View>
  );
}

const st = StyleSheet.create({
  card: { backgroundColor: colors.card, borderRadius: 18, padding: space(4), gap: space(2) },
  h: { color: colors.text, fontSize: 17, fontWeight: "700" },
  big: { color: colors.text, fontSize: 32, fontWeight: "700", letterSpacing: -0.5, fontVariant: ["tabular-nums"] },
  body: { color: colors.text, fontSize: 15, lineHeight: 21 },
  meta: { color: colors.muted, fontSize: 13, lineHeight: 18 },
  tiles: { flexDirection: "row", flexWrap: "wrap", rowGap: space(4) },
  tile: { width: "50%", paddingRight: space(3), minHeight: 44 },
  pill: { minHeight: 48, borderRadius: 999, alignItems: "center", justifyContent: "center", marginTop: space(2) },
  pillText: { fontSize: 16, fontWeight: "700" },
  stop: { flexDirection: "row", gap: space(3), alignItems: "flex-start", minHeight: 44, paddingVertical: space(1) },
  dot: { width: 18, height: 18, borderRadius: 9, borderWidth: 2, borderColor: colors.muted, marginTop: 2 },
  input: { flex: 1, color: colors.text, fontSize: 16, minHeight: 64, textAlignVertical: "top", paddingTop: space(2) },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: space(2) },
  chip: { minHeight: 36, borderRadius: 999, backgroundColor: "#202024", paddingHorizontal: space(3), justifyContent: "center" },
  chipText: { color: colors.text, fontSize: 14 },
  field: { color: colors.text, fontSize: 15, minHeight: 44, borderRadius: 12, backgroundColor: "#1C1C20", paddingHorizontal: space(3), paddingVertical: space(2) },
});
