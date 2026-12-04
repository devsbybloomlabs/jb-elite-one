// Clock in / clock out (HR self-service, MOB-06). Starting and stopping background location follows the clock. One
// clock-in per day (the server refuses a second), so after clocking out the day is done.
import { useCallback, useEffect, useState } from "react";
import { Button, Card, H2, P, Row, Banner } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { clock, ClockState, fetchClock, syncTracking } from "./tracking";

const STATE_TEXT: Record<ClockState, string> = {
  in: "You are clocked in. Location sharing runs only while you are clocked in.",
  out: "Clocked out for today.",
  none: "You are not clocked in.",
};

export function WorkHours() {
  const { user } = useAuth();
  const [state, setState] = useState<ClockState | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ tone: "error" | "info"; text: string } | null>(null);

  const refresh = useCallback(async () => { setState(await fetchClock()); }, []);

  // wait for the session (see LocationSettings): the clock is read only once the user is known
  useEffect(() => { if (user) void refresh(); }, [user?.id, refresh]); // eslint-disable-line react-hooks/exhaustive-deps

  async function toggle() {
    if (!user || state === null || state === "out") return;
    setBusy(true);
    setNote(null);
    const next = state === "in" ? "out" : "in";
    try {
      await clock(next);
      setState(next === "in" ? "in" : "out");
      await syncTracking(user.id, next === "in");
      setNote({ tone: "info", text: next === "in" ? "Clocked in. Location sharing starts if you agreed below." : "Clocked out. Location sharing has stopped." });
    } catch (e) {
      setNote({ tone: "error", text: e instanceof Error ? e.message : "Could not clock. Try again when you are online." });
      void refresh();
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <H2>Work hours</H2>
      <P muted>{state === null ? "Checking your clock..." : STATE_TEXT[state]}</P>
      {note ? <Banner tone={note.tone === "error" ? "error" : "info"}>{note.text}</Banner> : null}
      {state !== "out" ? (
        <Row>
          <Button title={state === "in" ? "Clock out" : "Clock in"} label={state === "in" ? "Clock out of work" : "Clock in to work"}
            busy={busy} disabled={state === null} onPress={toggle} />
        </Row>
      ) : null}
    </Card>
  );
}
