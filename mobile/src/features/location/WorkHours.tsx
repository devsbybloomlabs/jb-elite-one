// Clock in / clock out (HR self-service, MOB-06). Starting and stopping background location follows the clock.
import { useCallback, useEffect, useState } from "react";
import { Button, Card, H2, P, Row, Banner } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { clock, fetchClockedIn, syncTracking } from "./tracking";

export function WorkHours() {
  const { user } = useAuth();
  const [clockedIn, setClockedIn] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ tone: "error" | "info"; text: string } | null>(null);

  const refresh = useCallback(async () => {
    const now = await fetchClockedIn();
    setClockedIn(now);
  }, []);

  // wait for the session (see LocationSettings): the clock is read only once the user is known
  useEffect(() => { if (user) void refresh(); }, [user?.id, refresh]); // eslint-disable-line react-hooks/exhaustive-deps

  async function toggle() {
    if (!user) return;
    setBusy(true);
    setNote(null);
    const next = clockedIn ? "out" : "in";
    try {
      await clock(next);
      setClockedIn(next === "in");
      await syncTracking(user.id, next === "in");
      setNote({ tone: "info", text: next === "in" ? "Clocked in. Location sharing starts if you agreed below." : "Clocked out. Location sharing has stopped." });
    } catch (e) {
      setNote({ tone: "error", text: e instanceof Error ? e.message : "Could not clock. Try again when you are online." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <H2>Work hours</H2>
      <P muted>
        {clockedIn === null ? "Checking your clock..." : clockedIn ? "You are clocked in." : "You are not clocked in."}
      </P>
      {note ? <Banner tone={note.tone === "error" ? "error" : "info"}>{note.text}</Banner> : null}
      <Row>
        <Button title={clockedIn ? "Clock out" : "Clock in"} label={clockedIn ? "Clock out of work" : "Clock in to work"}
          busy={busy} disabled={clockedIn === null} onPress={toggle} />
      </Row>
    </Card>
  );
}
