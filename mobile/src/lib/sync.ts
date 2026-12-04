// Keeps the outbox moving: flush on start, when the connection comes back, when the app returns to the foreground,
// and every 30 seconds while anything is waiting.
import NetInfo from "@react-native-community/netinfo";
import { AppState } from "react-native";
import { outbox } from "./outbox";

let started = false;

export function startSync() {
  if (started) return;
  started = true;
  void outbox.flush();
  NetInfo.addEventListener((s) => { if (s.isConnected) void outbox.flush(); });
  AppState.addEventListener("change", (st) => { if (st === "active") void outbox.flush(); });
  setInterval(() => { if (outbox.pendingCount() > 0) void outbox.flush(); }, 30_000);
}
