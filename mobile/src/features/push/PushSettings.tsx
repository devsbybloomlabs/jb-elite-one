// Settings: push status for this phone (MOB-04). Says "Push not set up on this build" on web and builds without an
// EAS project, instead of failing.
import { useEffect, useState } from "react";
import { Banner, Button, Card, H2, P } from "@/components/ui";
import { enablePush, pushSupported } from "./register";
import { PUSH_STATUS_TEXT, PushStatus, subscribePush } from "./status";

export function PushSettings() {
  const [status, setStatus] = useState<PushStatus>("unknown");
  const [busy, setBusy] = useState(false);
  useEffect(() => subscribePush((s) => setStatus(s)), []);

  async function turnOn() {
    setBusy(true);
    try { await enablePush({ ask: true }); } finally { setBusy(false); }
  }

  const canTurnOn = pushSupported() && status !== "on" && status !== "denied" && status !== "unknown";
  return (
    <Card>
      <H2>Notifications</H2>
      <P>{PUSH_STATUS_TEXT[status]}</P>
      {status === "error" ? <Banner tone="error">Check your connection, then try again.</Banner> : null}
      {canTurnOn ? <Button title="Turn on alerts" label="Turn on alerts for this phone" busy={busy} onPress={turnOn} /> : null}
    </Card>
  );
}
