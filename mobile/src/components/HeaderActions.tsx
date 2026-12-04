// Right side of every tab header: what is waiting to sync, and Settings.
import Ionicons from "@expo/vector-icons/Ionicons";
import { router } from "expo-router";
import { Pressable } from "react-native";
import { SyncBadge } from "@/components/SyncBadge";
import { colors } from "@/lib/theme";

export const headerTheme = {
  headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text, headerTitleStyle: { fontWeight: "700" as const },
};

export function HeaderActions() {
  return (
    <>
      <SyncBadge />
      <Pressable accessibilityRole="button" accessibilityLabel="Settings" onPress={() => router.push("/settings")}
        style={{ minWidth: 44, minHeight: 44, alignItems: "center", justifyContent: "center", marginRight: 8 }}>
        <Ionicons name="settings-outline" size={22} color={colors.text} />
      </Pressable>
    </>
  );
}

/** One header per screen: tabs with a list and detail pages use their own stack's header (with a back button). */
export function stackOptions(contentBg: string) {
  return { ...headerTheme, headerShown: true, headerRight: () => <HeaderActions />, contentStyle: { backgroundColor: contentBg } };
}
