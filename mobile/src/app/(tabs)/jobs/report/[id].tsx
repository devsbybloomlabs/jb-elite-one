// MOB-03 after-work report (SVC-06 shape). Validated on the phone first (features/jobs/report.ts), then queued, so it
// files with no signal and replays after the check-in that came before it (MOB-05).
import { Stack, router, useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { Banner, Button, Card, Field, H2, P, Row, Screen } from "@/components/ui";
import { colors, radius, space } from "@/lib/theme";
import { outcomeText, queueReport, searchParts, Part, WorkOrderDetail } from "@/features/jobs/api";
import { emptyReport, ReportErrors, ReportForm, SEVERITIES, validateReport } from "@/features/jobs/report";
import { useApi } from "@/lib/useApi";

export default function ReportScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { data: job } = useApi<WorkOrderDetail>(`/service/work-orders/${id}`);
  const [form, setForm] = useState<ReportForm>(emptyReport);
  const [errors, setErrors] = useState<ReportErrors>({});
  const [banner, setBanner] = useState<{ tone: "ok" | "info" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<Part[]>([]);
  const [searchNote, setSearchNote] = useState<string | null>(null);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) { setFound([]); setSearchNote(null); return; }
    let live = true; // an older, slower search must not overwrite the newer one
    const t = setTimeout(() => {
      searchParts(q).then((r) => { if (!live) return; setFound(r); setSearchNote(r.length ? null : "No parts match"); })
        .catch(() => {
          if (!live) return;
          setFound([]); setSearchNote("Part search needs a connection. Type the SKU in the part line instead.");
        });
    }, 300);
    return () => { live = false; clearTimeout(t); };
  }, [query]);

  const set = <K extends keyof ReportForm>(k: K, v: ReportForm[K]) => setForm((f) => ({ ...f, [k]: v }));
  const setPart = (i: number, patch: Partial<{ sku: string; qty: string }>) =>
    setForm((f) => ({ ...f, parts: f.parts.map((p, j) => (j === i ? { ...p, ...patch } : p)) }));
  const addPart = (p: Part) => {
    setForm((f) => (f.parts.some((x) => x.sku === p.sku) ? f : { ...f, parts: [...f.parts, { sku: p.sku, qty: "1" }] }));
    setQuery("");
  };

  async function submit() {
    const { errors: errs, body } = validateReport(form);
    setErrors(errs);
    if (!body) { setBanner({ tone: "error", text: "Fix the highlighted fields, then file again." }); return; }
    setBusy(true);
    const item = await queueReport(id, body);
    setBusy(false);
    if (item.status === "parked") { setBanner({ tone: "error", text: outcomeText(item).text }); return; }
    router.replace(`/jobs/${id}`);
  }

  return (
    <Screen>
      <Stack.Screen options={{ headerShown: true, title: job ? `Report ${job.number}` : "After-work report" }} />
      {banner ? <Banner tone={banner.tone === "error" ? "error" : "info"}>{banner.text}</Banner> : null}

      <Field label="What you found" multiline value={form.findings} onChangeText={(v) => set("findings", v)}
        error={errors.findings} hint="The symptoms and the state of the machine when you arrived" />
      <Field label="What you did" multiline value={form.actions} onChangeText={(v) => set("actions", v)}
        error={errors.actions} />
      <Field label="Root cause (optional)" value={form.root_cause} onChangeText={(v) => set("root_cause", v)}
        error={errors.root_cause} />

      <P style={s.label}>Severity</P>
      <Row>
        {SEVERITIES.map((sev) => {
          const on = form.severity === sev;
          return (
            <Pressable key={sev} accessibilityRole="radio" accessibilityLabel={`Severity ${sev}`}
              accessibilityState={{ selected: on }} onPress={() => set("severity", sev)}
              style={[s.choice, on && { borderColor: colors.blue, backgroundColor: "#12324A" }]}>
              <Text style={[s.choiceText, on && { color: colors.white }]}>{sev}</Text>
            </Pressable>
          );
        })}
      </Row>

      <H2>Parts used</H2>
      <Field label="Find a part" value={query} onChangeText={setQuery} placeholder="Type a SKU or part name"
        autoCapitalize="characters" autoCorrect={false} hint={searchNote ?? undefined} />
      {found.map((p) => (
        <Pressable key={p.sku} accessibilityRole="button" accessibilityLabel={`Add part ${p.sku}, ${p.description}`}
          onPress={() => addPart(p)} style={s.result}>
          <Text style={s.resultSku}>{p.sku}</Text>
          <Text style={s.resultText}>{p.description}</Text>
        </Pressable>
      ))}
      {form.parts.map((p, i) => (
        <Card key={i} style={{ gap: space(2) }}>
          <Field label={`Part ${i + 1} SKU`} value={p.sku} autoCapitalize="characters" autoCorrect={false}
            onChangeText={(v) => setPart(i, { sku: v })} />
          <Row>
            <View style={{ flex: 1 }}>
              <Field label={`Quantity for part ${i + 1}`} value={p.qty} keyboardType="number-pad"
                onChangeText={(v) => setPart(i, { qty: v })} />
            </View>
            <Button title="Remove" variant="ghost" label={`Remove part ${i + 1}`}
              onPress={() => set("parts", form.parts.filter((_, j) => j !== i))} />
          </Row>
        </Card>
      ))}
      {errors.parts ? <Banner tone="error">{errors.parts}</Banner> : null}
      {!form.parts.length ? <P muted>No parts added.</P> : null}

      <H2>Outcome</H2>
      <Row>
        {[{ v: true, t: "Fixed" }, { v: false, t: "Not fixed" }].map((o) => (
          <Pressable key={o.t} accessibilityRole="checkbox" accessibilityLabel={o.t}
            accessibilityState={{ checked: form.fixed === o.v }} onPress={() => set("fixed", o.v)}
            style={[s.choice, form.fixed === o.v && { borderColor: colors.blue, backgroundColor: "#12324A" }]}>
            <Text style={[s.choiceText, form.fixed === o.v && { color: colors.white }]}>{o.t}</Text>
          </Pressable>
        ))}
      </Row>
      {!form.fixed ? (
        <Field label="Follow-up needed" multiline value={form.follow_up} onChangeText={(v) => set("follow_up", v)}
          error={errors.follow_up} hint="What the service manager should book next" />
      ) : null}

      <Field label="Customer sign-off name" value={form.signoff} onChangeText={(v) => set("signoff", v)}
        error={errors.signoff} hint="The person at the site who accepted the repair" />

      <Button title="File report" label="File the after-work report" busy={busy} onPress={submit} />
      <P muted style={{ textAlign: "center" }}>If you have no signal, the report is saved on this phone and sent when you are back online.</P>
    </Screen>
  );
}

const s = StyleSheet.create({
  label: { color: colors.text, fontSize: 14, fontWeight: "600" },
  choice: { flex: 1, minHeight: 48, borderWidth: 1, borderColor: colors.border, borderRadius: radius, alignItems: "center", justifyContent: "center" },
  choiceText: { color: colors.muted, fontSize: 16, fontWeight: "600", textTransform: "capitalize" },
  result: { minHeight: 48, borderWidth: 1, borderColor: colors.border, borderRadius: radius, padding: space(3), backgroundColor: colors.card, justifyContent: "center" },
  resultSku: { color: colors.blueSoft, fontWeight: "700" },
  resultText: { color: colors.text },
});
