/**
 * Decides when first-login onboarding (P21 G) opens; the screens themselves load on demand (Onboarding.jsx). Opens by
 * itself once the welcome has left, for anyone whose `prefs.onboarding` has neither `done_at` nor `skipped` (never in an
 * automated browser unless localStorage.jb_force_onboarding is set), resuming at the saved chapter. `openOnboarding()`
 * replays it from chapter 1 (the Me sheet, Help Desk). Mounted once in the shell, inside the tour provider.
 */
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { CHAPTERS, onboardingDue, takeOnboardingReplay, useWelcomeShowing } from "@/lib/arrival";
import { useAuth } from "@/lib/auth";

const Onboarding = lazy(() => import("./Onboarding"));

export default function OnboardingHost() {
  const { status, user } = useAuth();
  const welcome = useWelcomeShowing();
  const [open, setOpen] = useState(null);  // null, or { step, replay }
  const handled = useRef(null);  // the user id it has already opened for (or decided not to) this session

  useEffect(() => {
    if (status !== "ready" || !user?.id || welcome || open || handled.current === user.id) return undefined;
    // a short pause lets the first screen paint under it, so closing it lands somewhere real
    const t = setTimeout(() => {
      handled.current = user.id;
      if (onboardingDue(user)) {
        const saved = Number(user.prefs?.onboarding?.step) || 1;
        setOpen({ step: Math.min(CHAPTERS, Math.max(1, saved)), replay: false });
      }
    }, 350);
    return () => clearTimeout(t);
  }, [status, user, welcome, open]);

  useEffect(() => {
    const replay = () => { takeOnboardingReplay(); setOpen({ step: 1, replay: true }); };
    if (takeOnboardingReplay()) setOpen({ step: 1, replay: true });
    window.addEventListener("jb:onboarding", replay);
    return () => window.removeEventListener("jb:onboarding", replay);
  }, []);

  if (!open) return null;
  return (
    <Suspense fallback={null}>
      <Onboarding initialStep={open.step} replay={open.replay} onClose={() => setOpen(null)} />
    </Suspense>
  );
}
