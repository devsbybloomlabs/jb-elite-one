// Tabs by permission (MOB-01): each tab shows only when the signed-in role has that module, like the web sidebar.
import Ionicons from "@expo/vector-icons/Ionicons";
import { Redirect } from "expo-router";
import { Tabs } from "expo-router/js-tabs";
import { HeaderActions } from "@/components/HeaderActions";
import { Loading } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { colors } from "@/lib/theme";

type Icon = keyof typeof Ionicons.glyphMap;
const icon = (name: Icon) => ({ color, size }: { color: unknown; size: number }) => <Ionicons name={name} color={String(color ?? colors.muted)} size={size} />;

export default function TabsLayout() {
  const { ready, user, can } = useAuth();
  if (!ready) return <Loading />;
  if (!user) return <Redirect href="/login" />;
  const show = (ok: boolean) => (ok ? undefined : null);
  return (
    <Tabs screenOptions={{
      headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text, headerTitleStyle: { fontWeight: "700" },
      tabBarStyle: { backgroundColor: colors.bg, borderTopColor: colors.border, minHeight: 60 },
      tabBarActiveTintColor: colors.blue, tabBarInactiveTintColor: colors.muted,
      sceneStyle: { backgroundColor: colors.bg },
      headerRight: () => <HeaderActions />,
    }}>
      <Tabs.Screen name="index" options={{ title: "Today", tabBarIcon: icon("today-outline") }} />
      <Tabs.Screen name="visits" options={{ headerShown: false, title: "Visits", href: show(can("field")), tabBarIcon: icon("location-outline") }} />
      <Tabs.Screen name="jobs" options={{ headerShown: false, title: "Jobs", href: show(can("service")), tabBarIcon: icon("construct-outline") }} />
      <Tabs.Screen name="approvals" options={{ headerShown: false, title: "Approvals", tabBarIcon: icon("checkmark-done-outline") }} />
      <Tabs.Screen name="expenses" options={{ headerShown: false, title: "Expenses", href: show(can("expenses")), tabBarIcon: icon("receipt-outline") }} />
      <Tabs.Screen name="alerts" options={{ title: "Alerts", tabBarIcon: icon("notifications-outline") }} />
    </Tabs>
  );
}
