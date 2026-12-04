// One header for the whole tab: the list and its detail pages share this stack's header (back button included), so
// the tab bar does not add a second one.
import { Stack } from "expo-router";
import { stackOptions } from "@/components/HeaderActions";
import { colors } from "@/lib/theme";

export const unstable_settings = { initialRouteName: "index" };

export default function Layout() {
  return (
    <Stack screenOptions={stackOptions(colors.bg)}>
      <Stack.Screen name="index" options={{ title: "Approvals" }} />
    </Stack>
  );
}
