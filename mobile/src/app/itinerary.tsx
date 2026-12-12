// Itinerary (P23, SOP step 1): plan the day, tick items done or skip them, add items, review and submit.
// Every change goes through the offline queue; what is still waiting shows on the list at once.
import { useEffect, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { Banner, Button, Card, Empty, Field, H2, P, Pill, Row, Screen } from "@/components/ui";
import { outbox } from "@/lib/outbox";
import { useApi } from "@/lib/useApi";
import { colors, space } from "@/lib/theme";
import { useOutboxItems } from "@/features/jobs/useOutboxItems";
import { noticeFor, type Notice } from "@/features/field/notices";
import {
  applyPendingDay, dayChips, emptyDraft, entryBody, groupFor, KINDS, localISO, reviewItems, timeRange, validateDraft,
  type Day, type Draft, type PlanItem,
} from "@/features/itinerary/plan";

type Customer = { code: string; name: string };

const STATUS_WORDS: Record<string, string> = { planned: "Planned", done: "Done", skipped: "Skipped", cancelled: "Cancelled" };

export default function ItineraryScreen() {
  const [today] = useState(() => localISO());
  const [date, setDate] = useState(today);
  const day = useApi<Day>(`/itinerary?date=${date}`);
  const queued = useOutboxItems();
  const [adding, setAdding] = useState(false);
  const [review, setReview] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  const mine = queued.filter((q) => q.path.startsWith("/itinerary"));
  const sentCount = mine.length;
  useEffect(() => { void day.reload(); }, [sentCount]); // a queued change went through: take the server's copy

  const view = day.data ? applyPendingDay(day.data, mine) : null;
  const editable = day.data?.editable !== false;
  const chips = dayChips(today);

  const setStatus = (it: PlanItem, status: "done" | "skipped" | "planned") => {
    void outbox.submit({ label: `${status === "done" ? "Done" : status === "skipped" ? "Skip" : "Reopen"}: ${it.title}`.slice(0, 60),
      group: groupFor(date), path: `/itinerary/${encodeURIComponent(it.id)}/status`, json: { status } });
  };
  const submit = async () => {
    setBusy(true);
    setNotice(null);
    try {
      const item = await outbox.submit({ label: "Submit itinerary", group: groupFor(date), path: `/itinerary/days/${date}/submit`, json: {} });
      setNotice(noticeFor(item, "Itinerary submitted"));
      if (item.status !== "parked") setReview(false);
      if (item.status === "sent") void day.reload();
    } finally { setBusy(false); }
  };

  return (
    <Screen refreshing={day.loading} onRefresh={() => void day.reload()}>
      <View style={st.chips} accessibilityLabel="Days">
        {chips.map((c) => (
          <Pressable key={c.date} accessibilityRole="button" accessibilityState={{ selected: c.date === date }} accessibilityLabel={`Day ${c.label}`}
            onPress={() => { setDate(c.date); setAdding(false); setReview(false); setNotice(null); }}
            style={[st.chip, c.date === date && { backgroundColor: colors.blue }]}>
            <Text style={[st.chipText, c.date === date && { color: "#0A0A0B", fontWeight: "700" }]}>{c.label}</Text>
          </Pressable>
        ))}
      </View>
      {day.stale ? <Banner tone="warn">You are offline. Showing what was last loaded; changes will sync.</Banner> : null}
      {day.error && !day.data ? <P muted>{day.error}</P> : null}
      {view ? (
        <Row style={{ justifyContent: "space-between" }}>
          <H2>{`${view.done} of ${reviewItems(view.items).length} done`}</H2>
          {view.submitted ? <Pill value="submitted" /> : <Pill value="not submitted" />}
        </Row>
      ) : null}
      {day.data?.updated_after_submit ? <P muted>You changed this plan after submitting it.</P> : null}
      {view && !view.items.length ? <Empty>Nothing planned for this day yet.</Empty> : null}
      {view?.items.map((it) => (
        <Row key={it.id} style={st.item} >
          <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: it.done, disabled: it.source !== "entry" || !!it.pending }}
            accessibilityLabel={`${it.title}, ${it.done ? "done" : "not done"}`} disabled={it.source !== "entry" || !!it.pending || !editable}
            onPress={() => setStatus(it, it.done ? "planned" : "done")} hitSlop={8} style={st.tick}>
            <View style={[st.dot, it.done && { backgroundColor: colors.blue, borderColor: colors.blue }]} />
          </Pressable>
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={[st.title, (it.done || it.status === "skipped") && { color: colors.muted, textDecorationLine: "line-through" }]}>{it.title}</Text>
            <Text style={st.meta}>{`${timeRange(it)} · ${it.kind_label}${it.customer_name && it.customer_name !== it.title ? ` · ${it.customer_name}` : ""}`}</Text>
            {it.location ? <Text style={st.meta}>{it.location}</Text> : null}
            <Text style={st.meta}>{view.waiting.has(it.id) ? "Waiting to send" : STATUS_WORDS[it.status] || it.status}</Text>
          </View>
          {it.source === "entry" && !it.pending && !it.done && it.status !== "skipped" && editable ? (
            <Pressable accessibilityRole="button" accessibilityLabel={`Skip ${it.title}`} onPress={() => setStatus(it, "skipped")} style={st.skip}>
              <Text style={st.chipText}>Skip</Text>
            </Pressable>
          ) : it.status === "skipped" && it.source === "entry" && editable ? (
            <Pressable accessibilityRole="button" accessibilityLabel={`Reopen ${it.title}`} onPress={() => setStatus(it, "planned")} style={st.skip}>
              <Text style={st.chipText}>Reopen</Text>
            </Pressable>
          ) : null}
        </Row>
      ))}
      {notice ? <Banner tone={notice.tone === "error" ? "error" : notice.tone === "warn" ? "warn" : "ok"}>{notice.text}</Banner> : null}
      {editable && !adding && !review ? (
        <>
          <Button title="Add an item" onPress={() => setAdding(true)} variant="ghost" />
          <Button title={view?.submitted ? "Review and submit again" : "Review and submit"} onPress={() => { setReview(true); setNotice(null); }} />
        </>
      ) : null}
      {!editable ? <P muted>This day can no longer be changed.</P> : null}
      {adding ? <AddForm date={date} canVisit={day.data?.can_plan_visits !== false} onClose={() => setAdding(false)} /> : null}
      {review && view ? (
        <Card label="Review your plan">
          <H2>Review your plan</H2>
          {reviewItems(view.items).map((it) => (
            <Text key={it.id} style={st.title}>{`${it.start || "--:--"}  ${it.kind_label}: ${it.title}`}</Text>
          ))}
          {!reviewItems(view.items).length ? <P muted>Add at least one item before you submit.</P> : null}
          <Button title="Submit itinerary" busy={busy} disabled={!reviewItems(view.items).length} onPress={() => void submit()} />
          <Button title="Back" variant="ghost" onPress={() => setReview(false)} />
        </Card>
      ) : null}
    </Screen>
  );
}

function AddForm({ date, canVisit, onClose }: { date: string; canVisit: boolean; onClose: () => void }) {
  const [d, setD] = useState<Draft>(() => ({ ...emptyDraft(), kind: canVisit ? "visit" : "meeting" }));
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { const t = setTimeout(() => setTerm(q.trim()), 300); return () => clearTimeout(t); }, [q]);
  const found = useApi<{ items: Customer[] }>(d.kind === "visit" && !d.customer_code && term.length >= 2 ? `/customers?q=${encodeURIComponent(term)}&limit=6` : null);
  const set = (p: Partial<Draft>) => { setD((x) => ({ ...x, ...p })); setError(null); };
  const save = async () => {
    const bad = validateDraft(d);
    if (bad) { setError(bad); return; }
    setBusy(true);
    try {
      void outbox.submit({ label: `Itinerary: ${(d.title || d.customer_name || d.kind).slice(0, 40)}`, group: groupFor(date), path: "/itinerary", json: entryBody(d, date) });
      onClose();
    } finally { setBusy(false); }
  };
  return (
    <Card label="Add an item">
      <H2>Add an item</H2>
      <View style={st.chips}>
        {KINDS.filter((k) => canVisit || k.key !== "visit").map((k) => (
          <Pressable key={k.key} accessibilityRole="button" accessibilityState={{ selected: d.kind === k.key }} accessibilityLabel={k.label}
            onPress={() => set({ kind: k.key })} style={[st.chip, d.kind === k.key && { backgroundColor: colors.blue }]}>
            <Text style={[st.chipText, d.kind === k.key && { color: "#0A0A0B", fontWeight: "700" }]}>{k.label}</Text>
          </Pressable>
        ))}
      </View>
      {d.kind === "visit" ? (
        d.customer_code ? (
          <Row style={{ justifyContent: "space-between" }}>
            <Text style={st.title}>{d.customer_name}</Text>
            <Pressable accessibilityRole="button" accessibilityLabel="Change customer" onPress={() => set({ customer_code: "", customer_name: "" })} style={st.skip}>
              <Text style={st.chipText}>Change</Text>
            </Pressable>
          </Row>
        ) : (
          <View style={{ gap: space(2) }}>
            <Field label="Customer" value={q} onChangeText={setQ} placeholder="Search by name or code" autoCapitalize="none" />
            {(found.data?.items || []).map((c) => (
              <Pressable key={c.code} accessibilityRole="button" accessibilityLabel={`Choose ${c.name}`}
                onPress={() => { set({ customer_code: c.code, customer_name: c.name }); setQ(""); }} style={st.pick}>
                <Text style={st.title}>{c.name}</Text><Text style={st.meta}>{c.code}</Text>
              </Pressable>
            ))}
            {found.error && term.length >= 2 ? <P muted>{found.error}</P> : null}
          </View>
        )
      ) : null}
      <Field label={d.kind === "visit" ? "Title (optional)" : "Title"} value={d.title} onChangeText={(v) => set({ title: v })} />
      <Field label="Where" value={d.location} onChangeText={(v) => set({ location: v })} />
      <Row>
        <View style={{ flex: 1 }}><Field label="From (HH:MM)" value={d.start} onChangeText={(v) => set({ start: v })} placeholder="09:00" keyboardType="numbers-and-punctuation" /></View>
        <View style={{ flex: 1 }}><Field label="Until (HH:MM)" value={d.end} onChangeText={(v) => set({ end: v })} placeholder="10:30" keyboardType="numbers-and-punctuation" /></View>
      </Row>
      <Field label="Details" value={d.description} onChangeText={(v) => set({ description: v })} multiline />
      {error ? <Banner tone="error">{error}</Banner> : null}
      <Button title="Add to my day" busy={busy} onPress={() => void save()} />
      <Button title="Cancel" variant="ghost" onPress={onClose} />
    </Card>
  );
}

const st = StyleSheet.create({
  chips: { flexDirection: "row", flexWrap: "wrap", gap: space(2) },
  chip: { minHeight: 40, borderRadius: 999, backgroundColor: "#202024", paddingHorizontal: space(3), justifyContent: "center" },
  chipText: { color: colors.text, fontSize: 14 },
  item: { alignItems: "flex-start", backgroundColor: colors.card, borderRadius: 14, padding: space(3), gap: space(3) },
  tick: { minHeight: 44, minWidth: 28, justifyContent: "center" },
  dot: { width: 22, height: 22, borderRadius: 11, borderWidth: 2, borderColor: colors.muted },
  title: { color: colors.text, fontSize: 15, fontWeight: "600" },
  meta: { color: colors.muted, fontSize: 13, lineHeight: 18 },
  skip: { minHeight: 36, borderRadius: 999, backgroundColor: "#202024", paddingHorizontal: space(3), justifyContent: "center" },
  pick: { backgroundColor: "#1C1C20", borderRadius: 12, padding: space(3), gap: 2, minHeight: 44 },
});
