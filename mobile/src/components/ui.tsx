// Shared building blocks for every screen: consistent spacing, 44pt touch targets, labelled inputs.
import { ComponentRef, ReactNode, Ref } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, TextInput, TextInputProps, View, ViewStyle } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { colors, radius, space } from "@/lib/theme";

export function Screen({ children, refreshing, onRefresh, scroll = true }: {
  children: ReactNode; refreshing?: boolean; onRefresh?: () => void; scroll?: boolean;
}) {
  const body = <View style={{ padding: space(4), gap: space(3) }}>{children}</View>;
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={["left", "right"]}>
      {scroll ? (
        <ScrollView keyboardShouldPersistTaps="handled"
          refreshControl={onRefresh ? <RefreshControl refreshing={!!refreshing} onRefresh={onRefresh} tintColor={colors.blue} /> : undefined}>
          {body}
        </ScrollView>
      ) : body}
    </SafeAreaView>
  );
}

export function H1({ children }: { children: ReactNode }) {
  return <Text accessibilityRole="header" style={s.h1}>{children}</Text>;
}
export function H2({ children }: { children: ReactNode }) {
  return <Text accessibilityRole="header" style={s.h2}>{children}</Text>;
}
export function P({ children, muted, style }: { children: ReactNode; muted?: boolean; style?: object }) {
  return <Text style={[s.p, muted && { color: colors.muted }, style]}>{children}</Text>;
}

export function Card({ children, onPress, label, style }: { children: ReactNode; onPress?: () => void; label?: string; style?: ViewStyle }) {
  if (!onPress) return <View style={[s.card, style]}>{children}</View>;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress}
      style={({ pressed }) => [s.card, pressed && { opacity: 0.8 }, style]}>
      {children}
    </Pressable>
  );
}

export function Button({ title, onPress, busy, disabled, variant = "primary", label }: {
  title: string; onPress: () => void; busy?: boolean; disabled?: boolean; variant?: "primary" | "ghost" | "danger"; label?: string;
}) {
  const bg = variant === "primary" ? colors.blue : variant === "danger" ? colors.danger : "transparent";
  const fg = variant === "ghost" ? colors.text : "#0A0A0B";
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label || title} accessibilityState={{ disabled: !!(disabled || busy), busy: !!busy }}
      disabled={disabled || busy} onPress={onPress}
      style={({ pressed }) => [s.btn, { backgroundColor: bg, borderColor: variant === "ghost" ? colors.border : bg },
        (disabled || busy) && { opacity: 0.5 }, pressed && { opacity: 0.8 }]}>
      {busy ? <ActivityIndicator color={fg} /> : <Text style={[s.btnText, { color: fg }]}>{title}</Text>}
    </Pressable>
  );
}

export function Field({ label, error, hint, ref, ...props }: TextInputProps & { label: string; error?: string | null; hint?: string; ref?: Ref<ComponentRef<typeof TextInput>> }) {
  return (
    <View style={{ gap: space(1) }}>
      <Text style={s.label} nativeID={`lbl-${label}`}>{label}</Text>
      <TextInput ref={ref} accessibilityLabel={label} aria-label={label} placeholderTextColor={colors.muted}
        style={[s.input, props.multiline && { minHeight: 110, textAlignVertical: "top" }, error ? { borderColor: colors.danger } : null]} {...props} />
      {hint && !error ? <Text style={s.hint}>{hint}</Text> : null}
      {error ? <Text style={s.error} accessibilityLiveRegion="polite">{error}</Text> : null}
    </View>
  );
}

export function Banner({ tone = "info", children }: { tone?: "info" | "warn" | "error" | "ok"; children: ReactNode }) {
  const c = { info: colors.blue, warn: colors.warn, error: colors.danger, ok: colors.ok }[tone];
  return (
    <View accessibilityRole="alert" style={[s.banner, { borderColor: c }]}>
      <Text style={{ color: c, fontWeight: "600" }}>{children}</Text>
    </View>
  );
}

export function Pill({ value }: { value: string }) {
  const tone = /reject|fail|breach|overdue|parked|critical|urgent/i.test(value) ? colors.danger
    : /pending|waiting|planned|scheduled|draft|en_route/i.test(value) ? colors.warn
    : /done|approved|complete|sent|resolved|paid|on_site|checked_in/i.test(value) ? colors.ok : colors.blueSoft;
  return <Text style={[s.pill, { color: tone, borderColor: tone }]}>{value.replace(/_/g, " ")}</Text>;
}

export function Loading() {
  return <ActivityIndicator style={{ marginTop: space(8) }} color={colors.blue} />;
}

export function Empty({ children }: { children: ReactNode }) {
  return <P muted style={{ textAlign: "center", marginTop: space(6) }}>{children}</P>;
}

export function Row({ children, style }: { children: ReactNode; style?: ViewStyle }) {
  return <View style={[{ flexDirection: "row", alignItems: "center", gap: space(2) }, style]}>{children}</View>;
}

export const s = StyleSheet.create({
  h1: { color: colors.text, fontSize: 26, fontWeight: "700" },
  h2: { color: colors.text, fontSize: 18, fontWeight: "700", marginTop: space(2) },
  p: { color: colors.text, fontSize: 15, lineHeight: 21 },
  card: { backgroundColor: colors.card, borderColor: colors.border, borderWidth: 1, borderRadius: radius, padding: space(4), gap: space(1) },
  btn: { minHeight: 48, borderRadius: radius, borderWidth: 1, alignItems: "center", justifyContent: "center", paddingHorizontal: space(4) },
  btnText: { fontSize: 16, fontWeight: "700" },
  label: { color: colors.text, fontSize: 14, fontWeight: "600" },
  input: { minHeight: 48, borderWidth: 1, borderColor: colors.border, borderRadius: radius, color: colors.text,
    backgroundColor: "#111113", paddingHorizontal: space(3), paddingVertical: space(2), fontSize: 16 },
  hint: { color: colors.muted, fontSize: 13 },
  error: { color: colors.danger, fontSize: 13 },
  banner: { borderWidth: 1, borderRadius: radius, padding: space(3), backgroundColor: "#101012" },
  pill: { alignSelf: "flex-start", borderWidth: 1, borderRadius: 999, paddingHorizontal: space(2), paddingVertical: 2, fontSize: 12, textTransform: "capitalize", overflow: "hidden" },
});
