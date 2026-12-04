// What the rep is told after a write goes through the offline queue (MOB-05).
import type { OutboxItem } from "../../lib/outbox";

export type Notice = { tone: "ok" | "info" | "warn" | "error"; text: string };

/**
 * Sent: the server accepted it. Waiting or still sending: it is safe on this phone and will sync.
 * Parked: the server refused it, so its reason is shown (the Sync screen keeps it until retried or removed).
 */
export function noticeFor(item: Pick<OutboxItem, "status" | "error">, sentText = "Saved"): Notice {
  if (item.status === "sent") return { tone: "ok", text: sentText };
  if (item.status === "parked") return { tone: "error", text: item.error || "The server did not accept this. Check the details and try again." };
  return { tone: "warn", text: "Saved offline, will sync" };
}
