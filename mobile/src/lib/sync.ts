// Keeps the outbox moving: flush on start, when the connection comes back, when the app returns to the foreground,
// and every 30 seconds while anything is waiting. A push-token removal left by an offline sign-out goes the same way.
import NetInfo from "@react-native-community/netinfo";
import { AppState } from "react-native";
import { outbox } from "./outbox";
import { flushPendingUnregister } from "@/features/push/register";

let started = false;

export function startSync() {
  if (started) return;
  started = true;
  const kick = () => { void outbox.flush(); void flushPendingUnregister().catch(() => undefined); };
  kick();
  NetInfo.addEventListener((s) => { if (s.isConnected) kick(); });
  AppState.addEventListener("change", (st) => { if (st === "active") kick(); });
  setInterval(() => { if (outbox.pendingCount() > 0) void outbox.flush(); }, 30_000);
}
