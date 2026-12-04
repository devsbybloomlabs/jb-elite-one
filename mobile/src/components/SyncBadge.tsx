// Header button showing how many writes are still queued or need attention (MOB-05).
import { useEffect, useState } from "react";
import { Pressable, Text } from "react-native";
import { router } from "expo-router";
import { outbox, OutboxItem } from "@/lib/outbox";
import { colors } from "@/lib/theme";

export function SyncBadge() {
  const [items, setItems] = useState<OutboxItem[]>([]);
  useEffect(() => outbox.subscribe(setItems), []);
  const parked = items.filter((i) => i.status === "parked").length;
  const waiting = items.length - parked;
  if (!items.length) return null;
  const label = parked ? `${parked} to fix` : `${waiting} to sync`;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`Pending sync: ${label}`} onPress={() => router.push("/sync")}
      style={{ minHeight: 44, justifyContent: "center", paddingHorizontal: 12 }}>
      <Text style={{ color: parked ? colors.danger : colors.warn, fontWeight: "700" }}>{label}</Text>
    </Pressable>
  );
}
