// Account, notifications, location sharing, work hours and sign-out (MOB-04, MOB-06).
import { router } from "expo-router";
import { Button, Card, H2, P, Screen } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { PushSettings } from "@/features/push/PushSettings";
import { LocationSettings } from "@/features/location/LocationSettings";
import { WorkHours } from "@/features/location/WorkHours";

export default function Settings() {
  const { user, signOut } = useAuth();
  return (
    <Screen>
      <Card>
        <H2>{user?.name || ""}</H2>
        <P muted>{user?.email || ""}</P>
      </Card>
      <PushSettings />
      <WorkHours />
      <LocationSettings />
      <Button title="Pending sync" variant="ghost" label="Open pending sync" onPress={() => router.push("/sync")} />
      <Button title="Sign out" variant="danger" onPress={async () => { await signOut(); router.replace("/login"); }} />
    </Screen>
  );
}
