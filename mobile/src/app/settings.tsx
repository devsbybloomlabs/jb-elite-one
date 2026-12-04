// Account, notifications and location sharing. Agent B adds push and background-location controls here.
import { router } from "expo-router";
import { Button, Card, H2, P, Screen } from "@/components/ui";
import { useAuth } from "@/lib/auth";

export default function Settings() {
  const { user, signOut } = useAuth();
  return (
    <Screen>
      <Card>
        <H2>{user?.name || ""}</H2>
        <P muted>{user?.email || ""}</P>
      </Card>
      <Button title="Pending sync" variant="ghost" onPress={() => router.push("/sync")} />
      <Button title="Sign out" variant="danger" onPress={async () => { await signOut(); router.replace("/login"); }} />
    </Screen>
  );
}
