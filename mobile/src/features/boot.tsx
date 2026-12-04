// Mounted once inside the auth provider (app/_layout.tsx). Wires the phone features to the session: push listeners,
// the sign-in prompt for alerts, clock-driven background location, and clean-up on sign-out (MOB-04, MOB-06).
import { useEffect } from "react";
import { useAuth } from "@/lib/auth";
import { disablePush, maybePromptPush, watchTokenRotation } from "@/features/push/register";
import { initPushListeners } from "@/features/push/listeners";
import { setPushStatus } from "@/features/push/status";
import { clearBuffer, saveConsent } from "@/features/location/buffer";
import { fetchClockedIn, stopTracking, syncTracking } from "@/features/location/tracking";

export function FeatureBoot() {
  const { user, onSignOut } = useAuth();

  useEffect(() => initPushListeners(), []);
  useEffect(() => (user ? watchTokenRotation() : undefined), [user?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => onSignOut(async () => {
    await disablePush();
    await stopTracking();
    await clearBuffer();
    await saveConsent(null);
  }), [onSignOut]);

  useEffect(() => {
    if (!user) { setPushStatus("unknown"); return; }
    void maybePromptPush();
    void fetchClockedIn().then((clocked) => syncTracking(user.id, clocked));
  }, [user?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  return null;
}
