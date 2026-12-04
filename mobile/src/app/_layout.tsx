import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { AuthProvider } from "@/lib/auth";
import { startSync } from "@/lib/sync";
import { colors } from "@/lib/theme";

export default function RootLayout() {
  useEffect(() => { startSync(); }, []);
  return (
    <SafeAreaProvider>
      <AuthProvider>
        <StatusBar style="light" />
        <Stack screenOptions={{ headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text,
          contentStyle: { backgroundColor: colors.bg }, headerTitleStyle: { fontWeight: "700" } }}>
          <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
          <Stack.Screen name="login" options={{ headerShown: false }} />
          <Stack.Screen name="sync" options={{ title: "Pending sync" }} />
          <Stack.Screen name="settings" options={{ title: "Settings" }} />
        </Stack>
      </AuthProvider>
    </SafeAreaProvider>
  );
}
