// Account, notifications, location sharing, work hours and sign-out (MOB-04, MOB-06). Sign-out with changes still
// waiting to sync asks first: signing out discards them.
import { Redirect, router } from "expo-router";
import { useState } from "react";
import { Banner, Button, Card, H2, Loading, P, Screen } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { PushSettings } from "@/features/push/PushSettings";
import { LocationSettings } from "@/features/location/LocationSettings";
import { WorkHours } from "@/features/location/WorkHours";

export default function Settings() {
  const { ready, user, signOut } = useAuth();
  const [unsent, setUnsent] = useState(0);
  const [busy, setBusy] = useState(false);
  if (!ready) return <Loading />;
  if (!user) return <Redirect href="/login" />;

  async function out(discard: boolean) {
    setBusy(true);
    const r = await signOut({ discard });
    setBusy(false);
    if ("unsent" in r) setUnsent(r.unsent);
    else router.replace("/login");
  }

  const changes = `${unsent} unsent ${unsent === 1 ? "change" : "changes"}`;
  return (
    <Screen>
      <Card>
        <H2>{user.name}</H2>
        <P muted>{user.email}</P>
      </Card>
      <PushSettings />
      <WorkHours />
      <LocationSettings />
      <Button title="Pending sync" variant="ghost" label="Open pending sync" onPress={() => router.push("/sync")} />
      {unsent > 0 ? (
        <Card>
          <Banner tone="warn">{`This phone still has ${changes}. Signing out now discards them. Connect to the internet and let them sync first.`}</Banner>
          <Button title="Pending sync" variant="ghost" label="See what is waiting to sync" onPress={() => router.push("/sync")} />
          <Button title={`Sign out anyway (discard ${changes})`} variant="danger" busy={busy}
            label={`Sign out anyway and discard ${changes}`} onPress={() => void out(true)} />
          <Button title="Stay signed in" variant="ghost" onPress={() => setUnsent(0)} />
        </Card>
      ) : (
        <Button title="Sign out" variant="danger" busy={busy} onPress={() => void out(false)} />
      )}
    </Screen>
  );
}
