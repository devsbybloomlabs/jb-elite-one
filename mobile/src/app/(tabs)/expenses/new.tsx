// New claim (MOB-03 receipt capture): photo of the receipt, read it, check the prefilled details, then save or
// submit. Without a connection the receipt can't be read yet, but the claim can still be saved as a draft.
import { router, Stack } from "expo-router";
import { useState } from "react";
import { Pressable, Text, View } from "react-native";
import { Banner, Button, Field, H2, P, Row, Screen } from "@/components/ui";
import { ApiError, FilePart, NetworkError, request } from "@/lib/api";
import { outbox, uuid } from "@/lib/outbox";
import { colors, radius, space } from "@/lib/theme";
import { CURRENCIES } from "@/features/expenses/money";
import { ClaimDraft, ClaimErrors, emptyDraft, prefillFromOcr, validateClaimDraft } from "@/features/expenses/claim";
import { CaptureError, pickPhoto, takePhoto } from "@/features/field/capture";
import { noticeFor, Notice } from "@/features/field/notices";

// Dark header like the other tabs (the native default is white)
const headerTheme = { headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text, headerTitleStyle: { fontWeight: "700" as const } };

type Receipt = { id: string; duplicate_of?: string | null };

export default function NewClaim() {
  const [draft, setDraft] = useState<ClaimDraft>(() => emptyDraft());
  const [errors, setErrors] = useState<ClaimErrors>({});
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [lastFile, setLastFile] = useState<FilePart | null>(null);
  const [reading, setReading] = useState(false);
  const [receiptError, setReceiptError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"draft" | "submit" | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);

  const set = <K extends keyof ClaimDraft>(k: K) => (v: string) => {
    setDraft((d) => ({ ...d, [k]: v }));
    if (errors[k as keyof ClaimErrors]) setErrors((e) => ({ ...e, [k]: undefined }));
  };

  async function readReceipt(file: FilePart) {
    setReading(true);
    setReceiptError(null);
    setLastFile(file);
    try {
      const r = await request<Receipt & { ocr?: unknown }>("/expenses/receipts", { form: { file } });
      setReceipt({ id: r.data.id, duplicate_of: r.data.duplicate_of ?? null });
      setDraft((d) => prefillFromOcr(d, r.data.ocr as Parameters<typeof prefillFromOcr>[1]));
      setNotice({ tone: "ok", text: "Receipt read. Check the details below." });
    } catch (e) {
      setReceipt(null);
      setReceiptError(e instanceof NetworkError
        ? "No connection, so the receipt can't be read yet. Save the claim without it, or try again when you're online."
        : e instanceof ApiError ? e.message : "Could not read the receipt. Try again.");
    } finally {
      setReading(false);
    }
  }

  async function capture(fn: () => Promise<FilePart | null>) {
    setNotice(null);
    try {
      const file = await fn();
      if (file) await readReceipt(file);
    } catch (e) {
      setReceiptError(e instanceof CaptureError ? e.message : "Could not open the camera or photos.");
    }
  }

  async function save(submit: boolean) {
    const { errors: errs, amount_minor } = validateClaimDraft(draft);
    setErrors(errs);
    if (Object.keys(errs).length || amount_minor === undefined) return;
    setBusy(submit ? "submit" : "draft");
    setNotice(null);
    try {
      const group = `expense-new:${uuid()}`;
      const merchant = draft.merchant.trim();
      const createInput = {
        label: `New claim: ${merchant}`, group, path: "/expenses/claims",
        json: {
          receipt_id: receipt?.id, merchant, date: draft.date, amount_minor,
          currency: draft.currency, description: draft.description.trim() || undefined, settle_via: "reimbursement",
        },
      };
      let created;
      if (submit) {
        // create, then submit the claim it created: queued together so "Submit" still happens after an offline save
        const first = await outbox.enqueue(createInput);
        const second = await outbox.submit({ label: `Submit claim: ${merchant}`, group, path: "/expenses/claims/{id}/submit",
          after: first.id });
        created = outbox.get(first.id) ?? first;
        if (created.status === "sent" && second.status === "parked") {
          // the claim exists as a draft; the submit was refused, so open it and show why
          router.replace(`/expenses/${(created.response as { id: string }).id}`);
          return;
        }
      } else {
        created = await outbox.submit(createInput);
      }
      if (created.status === "parked") { setNotice(noticeFor(created)); return; }
      if (created.status !== "sent") {
        // No connection: everything is safe on this phone and goes in order once online.
        router.replace({ pathname: "/expenses", params: { queued: submit ? "submit" : "draft" } });
        return;
      }
      router.replace(`/expenses/${(created.response as { id: string }).id}`);
    } finally {
      setBusy(null);
    }
  }

  const duplicate = receipt?.duplicate_of;

  return (
    <>
      <Stack.Screen options={{ headerShown: true, title: "New claim", headerBackTitle: "Expenses", ...headerTheme }} />
      <Screen>
        <H2>Receipt</H2>
        <Row style={{ flexWrap: "wrap" }}>
          <View style={{ flex: 1, minWidth: 150 }}>
            <Button title="Take photo" busy={reading} label="Take a photo of the receipt" onPress={() => void capture(() => takePhoto("receipt"))} />
          </View>
          <View style={{ flex: 1, minWidth: 150 }}>
            <Button title="Choose photo" variant="ghost" disabled={reading} label="Choose a receipt photo" onPress={() => void capture(() => pickPhoto("receipt"))} />
          </View>
        </Row>
        <P muted>{receipt ? "Receipt attached. Details were read from it." : "No receipt yet. You can still save the claim without one."}</P>
        {receiptError ? <Banner tone="warn">{receiptError}</Banner> : null}
        {receiptError && lastFile ? (
          <Button title="Try reading the receipt again" variant="ghost" busy={reading} onPress={() => void readReceipt(lastFile)} />
        ) : null}
        {duplicate ? <Banner tone="warn">{`This receipt looks like claim ${duplicate}. Check it isn't claimed twice.`}</Banner> : null}
        {notice ? <Banner tone={notice.tone}>{notice.text}</Banner> : null}

        <H2>Details</H2>
        <Field label="Merchant" value={draft.merchant} onChangeText={set("merchant")} error={errors.merchant}
          placeholder="For example, Jollibee" autoCapitalize="words" maxLength={120} />
        <Field label="Date" value={draft.date} onChangeText={set("date")} error={errors.date}
          placeholder="YYYY-MM-DD" hint="The day on the receipt" autoCorrect={false} maxLength={10} />
        <Field label="Amount" value={draft.amount} onChangeText={set("amount")} error={errors.amount}
          placeholder="0.00" keyboardType="decimal-pad" hint="Total on the receipt, in major units (1250.50)" />
        <Text style={{ color: colors.text, fontSize: 14, fontWeight: "600" }}>Currency</Text>
        <View accessibilityRole="radiogroup" accessibilityLabel="Currency" style={{ flexDirection: "row", flexWrap: "wrap", gap: space(2) }}>
          {CURRENCIES.map((c) => {
            const on = draft.currency === c;
            return (
              <Pressable key={c} accessibilityRole="radio" accessibilityLabel={c} accessibilityState={{ checked: on }}
                onPress={() => set("currency")(c)}
                style={{ minHeight: 48, minWidth: 64, paddingHorizontal: space(3), borderRadius: radius, borderWidth: 1,
                  borderColor: on ? colors.blue : colors.border, backgroundColor: on ? colors.blue : colors.card,
                  alignItems: "center", justifyContent: "center" }}>
                <Text style={{ color: on ? "#0A0A0B" : colors.text, fontWeight: "700" }}>{c}</Text>
              </Pressable>
            );
          })}
        </View>
        {errors.currency ? <P style={{ color: colors.danger }}>{errors.currency}</P> : null}
        <Field label="Description (optional)" value={draft.description} onChangeText={set("description")} error={errors.description}
          multiline placeholder="What was it for?" />

        <Button title="Submit claim" busy={busy === "submit"} disabled={!!busy} label="Submit claim for approval" onPress={() => void save(true)} />
        <Button title="Save as draft" variant="ghost" busy={busy === "draft"} disabled={!!busy} label="Save claim as draft" onPress={() => void save(false)} />
      </Screen>
    </>
  );
}
