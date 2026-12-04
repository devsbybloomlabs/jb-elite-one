// "Share location at work" (MOB-06): the consent text from the server, agree or stop, what is recorded today.
// What this phone does comes from the phone's own state ("Sharing on this phone"); the agreement the server holds is
// shown on its own line. The explanation is on the screen, not in an alert, so it reads the same on every platform.
import { useEffect, useState } from "react";
import { Button, Banner, Card, H2, P, Row } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { outbox } from "@/lib/outbox";
import { formatWhen } from "@/features/field/visit";
import { useOutboxItems } from "@/features/jobs/useOutboxItems";
import { agreeConsent, backgroundAvailable, CONSENT_GROUP, ConsentInfo, enableOnPhone, fetchClockedIn, loadConsent,
  nativeTracking, recordedToday, requestLocationPermissions, stopTracking, syncTracking, withdrawConsent } from "./tracking";
import { clearBuffer, phoneState, PhoneState, readConsent, saveConsent } from "./buffer";

type Msg = { tone: "error" | "info" | "ok"; text: string };
type Info = ConsentInfo & { decided_at?: string | null };

export function LocationSettings() {
  const { user } = useAuth();
  const [info, setInfo] = useState<Info | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [phone, setPhone] = useState<PhoneState>("off");
  const [bgOk, setBgOk] = useState<boolean | null>(null);
  const [count, setCount] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<Msg | null>(null);
  const [explain, setExplain] = useState(false);
  const queued = useOutboxItems().filter((i) => i.group === CONSENT_GROUP);

  async function load() {
    let server: Info | null = null;
    try {
      server = await loadConsent();
      setInfo(server);
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : "Could not load the location settings");
    }
    if (!user) return;
    const c = await readConsent();
    const state = phoneState(c, user.id, server?.version);
    if (state === "renew" && c && !c.needsAgain) {
      // the consent text changed since this phone agreed: stop until the person reads it again
      await stopTracking();
      await clearBuffer();
      await saveConsent({ ...c, granted: false, needsAgain: true });
    }
    setPhone(state);
    setBgOk(nativeTracking() ? await backgroundAvailable() : null);
    try { setCount(await recordedToday()); } catch { setCount(null); }
  }

  // wait for the session: a request sent before the token is loaded is refused as "Not signed in"
  useEffect(() => { if (user) void load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [user?.id]);

  if (!info) {
    return (
      <Card>
        <H2>Share location at work</H2>
        {loadError ? <Banner tone="error">{loadError}</Banner> : <P muted>Loading...</P>}
      </Card>
    );
  }
  if (!info.eligible) {
    return (
      <Card>
        <H2>Share location at work</H2>
        <P muted>Location sharing is for field roles. It does not apply to your account.</P>
      </Card>
    );
  }

  const web = !nativeTracking();
  const withdrawing = queued.some((i) => i.status !== "parked");

  /** Asks the phone for location ("Always" too). False, with a message, when location stays off. */
  async function permissions(): Promise<{ ok: boolean; background: boolean }> {
    if (web) return { ok: true, background: false };
    const perm = await requestLocationPermissions();
    if (!perm.foreground) {
      setMsg({ tone: "error", text: "Location is off for JB Elite. Allow it in the phone's Settings to share." });
      return { ok: false, background: false };
    }
    return { ok: true, background: perm.background };
  }

  async function after(background: boolean) {
    if (!user) return;
    if (web) {
      setMsg({ tone: "info", text: "Recorded. Background location only runs in the JB Elite phone app, not in the browser." });
    } else if (!background) {
      setMsg({ tone: "info", text: "Recorded. Nothing is shared until you allow “Always” location for JB Elite in the phone's Settings." });
    } else {
      setMsg({ tone: "ok", text: "Thanks. Sharing starts when you clock in." });
      await syncTracking(user.id, await fetchClockedIn()); // starts only if already clocked in
    }
  }

  async function agree() {
    if (!user || !info) return;
    setBusy(true);
    setMsg(null);
    try {
      const p = await permissions();
      if (!p.ok) return;
      await agreeConsent(user.id, info);
      setExplain(false);
      await after(p.background);
    } catch (e) {
      setMsg({ tone: "error", text: e instanceof Error ? e.message : "Could not record your choice. Try again." });
    } finally {
      setBusy(false);
      void load();
    }
  }

  async function turnOnHere() {
    if (!user || !info) return;
    setBusy(true);
    setMsg(null);
    try {
      const p = await permissions();
      if (!p.ok) return;
      await enableOnPhone(user.id, info);
      await after(p.background);
    } finally {
      setBusy(false);
      void load();
    }
  }

  async function stop() {
    if (!user) return;
    setBusy(true);
    setMsg(null);
    const where = await withdrawConsent(user.id, info?.version ?? "");
    setMsg(where === "server"
      ? { tone: "ok", text: "Stopped. Nothing more is recorded from this phone." }
      : where === "queued"
        ? { tone: "info", text: "Stopped on this phone. The server is told when you are back online." }
        : { tone: "error", text: "Stopped on this phone, but the server did not accept the change. See Pending sync." });
    setBusy(false);
    void load();
  }

  const serverOn = info.granted && !withdrawing;
  const phoneText = phone === "on"
    ? "Sharing on this phone: on. It runs only while you are clocked in."
    : "Sharing on this phone: off. Nothing is recorded from this phone.";
  const serverText = withdrawing
    ? "Your agreement: stopping (waiting to sync)."
    : info.granted
      ? `Your agreement: given${info.decided_at ? ` ${formatWhen(info.decided_at)}` : ""}.`
      : "Your agreement: not given.";
  const askAgree = phone !== "on" && !serverOn;

  return (
    <Card>
      <H2>Share location at work</H2>
      <P>{info.text}</P>
      {web ? <Banner tone="info">Background location is not available in the browser. Use the JB Elite phone app to share while you work.</Banner> : null}
      {!web && bgOk === false && phone === "on" ? <Banner tone="warn">Background location is off. Allow &quot;Always&quot; in the phone&apos;s Settings.</Banner> : null}
      {phone === "renew" ? <Banner tone="warn">Location sharing needs your agreement again. Read the text above and agree to keep sharing.</Banner> : null}
      {msg ? <Banner tone={msg.tone === "error" ? "error" : msg.tone === "ok" ? "ok" : "info"}>{msg.text}</Banner> : null}
      <P muted>{phoneText}</P>
      <P muted>{serverText}</P>

      {serverOn && phone === "off" ? (
        <Button title="Turn on sharing on this phone" label="Turn on location sharing on this phone" busy={busy} onPress={turnOnHere} />
      ) : null}
      {(askAgree || phone === "renew") && !explain ? (
        <Button title="Read and agree" label="Read the location consent and agree" onPress={() => setExplain(true)} />
      ) : null}
      {(askAgree || phone === "renew") && explain ? (
        <Card style={{ gap: 8 }}>
          <P>
            Your phone asks for location while the app is closed, so dispatch sees where field staff are while they are clocked in.
            Android and iOS then ask for &quot;Always&quot; location. We ask only after you agree here, and you can stop at any time.
          </P>
          <Button title="Agree and continue" label="Agree to share location at work" busy={busy} onPress={agree} />
          <Button title="Not now" variant="ghost" label="Do not share location" onPress={() => setExplain(false)} />
        </Card>
      ) : null}
      {phone === "on" || serverOn ? <Button title="Stop sharing" variant="danger" label="Stop sharing my location" busy={busy} onPress={stop} /> : null}
      {queued.filter((i) => i.status === "parked").map((i) => (
        <Row key={i.id}>
          <Button title="Try again" variant="ghost" label="Try stopping location sharing again" onPress={() => void outbox.retry(i.id)} />
        </Row>
      ))}

      <Row style={{ justifyContent: "space-between" }}>
        <P muted>{count === null ? "Recorded today: unknown" : `Recorded today: ${count} point${count === 1 ? "" : "s"}`}</P>
        <Button title="Refresh" variant="ghost" label="Refresh what was recorded today" onPress={() => void load()} />
      </Row>
    </Card>
  );
}
