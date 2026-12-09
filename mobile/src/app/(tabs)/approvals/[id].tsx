// One approval (MOB-03): amount, who asked, the document it is about, and Approve or Reject. A reject needs a
// reason. Decisions go through the offline outbox, so a decision made without signal is kept and sent later.
import { Stack, router, useLocalSearchParams } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { Banner, Button, Card, Empty, Field, H1, H2, P, Pill, Row, Screen } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { colors } from "@/lib/theme";
import { outbox, OutboxItem } from "@/lib/outbox";
import { useApi } from "@/lib/useApi";
import { formatMinor } from "@/features/expenses/money";
import { queuedDecision, validateDecision } from "@/features/approvals/decision";
import { noticeFor, Notice } from "@/features/field/notices";
import { usePending } from "@/features/field/pending";
import { formatWhen } from "@/features/field/visit";

// Dark header like the other tabs (the native default is white)
const headerTheme = { headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text, headerTitleStyle: { fontWeight: "700" as const } };

type Approval = {
  id: string; title: string; doc_type: string; status: string; amount_minor?: number | null; currency?: string | null;
  requester?: { name?: string } | null; created_at?: string | null; reason?: string | null; link?: string | null;
  can_decide?: boolean; decided_at?: string | null; comment?: string | null;
};

export default function ApprovalDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { user } = useAuth();
  const a = useApi<Approval>(`/approvals/${id}`);
  const group = `approval:${id}`;
  const pending = usePending((i: OutboxItem) => i.group === group, () => { void a.reload(); });
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  // a refused decision usually means the approval moved on (decided elsewhere, step changed): show the server's state
  const parkedCount = pending.filter((p) => p.status === "parked").length;
  const lastParked = useRef(parkedCount);
  useEffect(() => {
    if (parkedCount > lastParked.current) void a.reload();
    lastParked.current = parkedCount;
  }, [parkedCount]); // eslint-disable-line react-hooks/exhaustive-deps

  if (a.error && !a.data) return <Screen><Banner tone="error">{`Could not open this approval: ${a.error}`}</Banner></Screen>;
  if (!a.data) return <Screen refreshing={a.loading}><P muted>Loading approval…</P></Screen>;
  const d = a.data;
  const queued = queuedDecision(pending.map((p) => ({ path: p.path, status: p.status, json: p.json })), id);
  const open = d.status === "pending" && !queued;
  const parked = pending.filter((p) => p.status === "parked");
  const canDecide = open && !!d.can_decide && parked.length === 0;
  const expenseId = d.link?.match(/^\/expenses\/claims\/([\w-]+)/)?.[1];

  async function decide(approve: boolean) {
    const err = validateDecision(approve, comment);
    setError(err);
    if (err) return;
    setBusy(true);
    try {
      const item = await outbox.submit({
        label: `${approve ? "Approve" : "Reject"} ${d.title}`, group, stamp: false, path: `/approvals/${id}/decide`,
        json: approve ? { approve: true } : { approve: false, comment: comment.trim() },
      });
      setNotice(item.status === "waiting" || item.status === "sending" ? null : noticeFor(item, approve ? "Approved" : "Rejected"));
      if (item.status === "parked" || item.status === "sent") void a.reload();
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Stack.Screen options={{ headerShown: true, title: "Approval", headerBackTitle: "Approvals", ...headerTheme }} />
      <Screen refreshing={a.loading} onRefresh={() => void a.reload()}>
        <H1>{d.title}</H1>
        <Row style={{ flexWrap: "wrap" }}>
          <Pill value={d.doc_type.replace(/_/g, " ")} />
          <Pill value={queued ? `${queued} (saving)` : d.status} />
        </Row>
        {a.stale ? <Banner tone="warn">Offline. Showing this approval as it was at your last sync.</Banner> : null}
        {pending.filter((p) => p.status !== "parked").map((p) => (
          <Banner key={p.id} tone="warn">{`${p.label}: Saved offline, will sync`}</Banner>
        ))}
        {parked.map((p) => (
          <Card key={p.id} style={{ borderColor: colors.danger }}>
            <P style={{ fontWeight: "700" }}>{`${p.label} was not accepted`}</P>
            <P>{p.error || "The server refused this decision."}</P>
            <Row style={{ flexWrap: "wrap" }}>
              {d.status === "pending" ? <Button title="Try again" variant="ghost" onPress={() => void outbox.retry(p.id)} /> : null}
              <Button title="Remove" variant="danger" label={`Remove ${p.label}`} onPress={() => void outbox.remove(p.id)} />
            </Row>
          </Card>
        ))}
        {notice ? <Banner tone={notice.tone}>{notice.text}</Banner> : null}

        <Card>
          <H2>Details</H2>
          <P>{`Amount: ${d.amount_minor != null ? formatMinor(d.amount_minor, d.currency) : "No amount"}`}</P>
          <P>{`Requested by: ${d.requester?.name ?? "Unknown"}${d.requester?.name && user && d.requester.name === user.name ? " (you)" : ""}`}</P>
          <P>{`Requested: ${formatWhen(d.created_at)}`}</P>
          {d.reason ? <P>{`Reason: ${d.reason}`}</P> : null}
          {d.link ? <P muted>{`Document: ${d.link}`}</P> : null}
          {expenseId ? <Button title="Open expense claim" variant="ghost" onPress={() => router.push(`/expenses/${expenseId}`)} /> : null}
        </Card>

        {canDecide ? (
          <Card>
            <H2>Decide</H2>
            <Field label="Reason (required to reject)" value={comment} error={error}
              onChangeText={(t) => { setComment(t); if (error) setError(null); }}
              placeholder="For example, receipt is unreadable" multiline />
            <Button title="Approve" busy={busy} label={`Approve ${d.title}`} onPress={() => void decide(true)} />
            <Button title="Reject" variant="danger" busy={busy} label={`Reject ${d.title}`} onPress={() => void decide(false)} />
          </Card>
        ) : null}
        {open && !d.can_decide ? <P muted>Only the approver on the current step can decide this.</P> : null}
        {open && d.can_decide && parked.length ? <P muted>Remove the refused decision above to decide again.</P> : null}
        {d.status !== "pending" ? <P muted>{`Decided${d.decided_at ? ` ${formatWhen(d.decided_at)}` : ""}${d.comment ? `: ${d.comment}` : ""}`}</P> : null}
      </Screen>
    </>
  );
}
