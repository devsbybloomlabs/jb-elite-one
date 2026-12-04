import { Stack } from "expo-router";
import { colors } from "@/lib/theme";

const header = { headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text, headerTitleStyle: { fontWeight: "700" as const } };

export default function Layout() {
  return <Stack screenOptions={{ headerShown: false, ...header, contentStyle: { backgroundColor: colors.bg } }} />;
}
