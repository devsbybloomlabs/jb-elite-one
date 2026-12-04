// "Share location at work" (MOB-06): the consent text from the server, agree or stop, what is recorded today.
// The explanation is on the screen, not in an alert, so it reads the same on every platform.
import { useEffect, useState } from "react";
import { Button, Banner, Card, H2, P, Row } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { agreeConsent, backgroundAvailable, ConsentInfo, fetchClockedIn, loadConsent, nativeTracking, recordedToday,
  requestLocationPermissions, syncTracking, withdrawConsent } from "./tracking";
import { readConsent } from "./buffer";

type Msg = { tone: "error" | "info" | "ok"; text: string };

export function LocationSettings() {
  const { user } = useAuth();
  const [info, setInfo] = useState<ConsentInfo | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [agreed, setAgreed] = useState(false);
  const [bgOk, setBgOk] = useState<boolean | null>(null);
  const [count, setCount] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<Msg | null>(null);
  const [explain, setExplain] = useState(false);

  async function load() {
    try {
      setInfo(await loadConsent());
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : "Could not load the location settings");
    }
    const c = await readConsent();
    setAgreed(!!c?.granted && c.userId === user?.id);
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

  const consented = agreed || info.granted;
  const web = !nativeTracking();

  async function agree() {
    if (!user || !info) return;
    setBusy(true);
    setMsg(null);
    try {
      let background = false;
      if (!web) {
        const perm = await requestLocationPermissions();
        if (!perm.foreground) {
          setMsg({ tone: "error", text: "Location is off for JB Elite. Allow it in the phone's Settings to share." });
          return;
        }
        background = perm.background;
      }
      await agreeConsent(user.id, info);
      setAgreed(true);
      setExplain(false);
      if (web) {
        setMsg({ tone: "info", text: "Recorded. Background location only runs in the JB Elite phone app, not in the browser." });
      } else if (!background) {
        setMsg({ tone: "info", text: "Recorded. Nothing is shared until you allow \u201cAlways\u201d location for JB Elite in the phone's Settings." });
      } else {
        setMsg({ tone: "ok", text: "Thanks. Sharing starts when you clock in." });
        await syncTracking(user.id, await fetchClockedIn()); // starts only if already clocked in
      }
    } catch (e) {
      setMsg({ tone: "error", text: e instanceof Error ? e.message : "Could not record your choice. Try again." });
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
    setAgreed(false);
    setMsg(where === "server"
      ? { tone: "ok", text: "Stopped. Nothing more is recorded from this phone." }
      : { tone: "info", text: "Stopped on this phone. We will update the server when you are back online." });
    setBusy(false);
    void load();
  }

  return (
    <Card>
      <H2>Share location at work</H2>
      <P>{info.text}</P>
      {web ? <Banner tone="info">Background location is not available in the browser. Use the JB Elite phone app to share while you work.</Banner> : null}
      {!web && bgOk === false ? <Banner tone="warn">Background location is off. Allow &quot;Always&quot; in the phone&apos;s Settings.</Banner> : null}
      {msg ? <Banner tone={msg.tone === "error" ? "error" : msg.tone === "ok" ? "ok" : "info"}>{msg.text}</Banner> : null}
      <P muted>{consented ? "You have agreed. Sharing runs only while you are clocked in." : "You have not agreed. Nothing is shared."}</P>

      {!consented && !explain ? (
        <Button title="Read and agree" label="Read the location consent and agree" onPress={() => setExplain(true)} />
      ) : null}
      {!consented && explain ? (
        <Card style={{ gap: 8 }}>
          <P>
            Your phone asks for location while the app is closed, so dispatch sees where field staff are during working hours.
            Android and iOS then ask for &quot;Always&quot; location. We ask only after you agree here, and you can stop at any time.
          </P>
          <Button title="Agree and continue" label="Agree to share location at work" busy={busy} onPress={agree} />
          <Button title="Not now" variant="ghost" label="Do not share location" onPress={() => setExplain(false)} />
        </Card>
      ) : null}
      {consented ? <Button title="Stop sharing" variant="danger" label="Stop sharing my location" busy={busy} onPress={stop} /> : null}

      <Row style={{ justifyContent: "space-between" }}>
        <P muted>{count === null ? "Recorded today: unknown" : `Recorded today: ${count} point${count === 1 ? "" : "s"}`}</P>
        <Button title="Refresh" variant="ghost" label="Refresh what was recorded today" onPress={() => void load()} />
      </Row>
    </Card>
  );
}
