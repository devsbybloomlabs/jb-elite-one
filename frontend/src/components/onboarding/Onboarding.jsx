/**
 * First-login onboarding (P21 G): a full-screen Stepper of five chapters over the aurora, skippable at any point.
 *   1 Welcome: name, role, team and manager
 *   2 Your day starts here: a preview of their own first screen
 *   3 Make it yours: photo, theme, Motion and effects, menu, sounds and haptics (and the background where offered)
 *   4 Permissions, each explained before the browser asks: notifications, location, the privacy notice, two-factor
 *   5 Hand off to the spotlight tour, trimmed to the role (lib/tour.jsx start({ trimmed: true }))
 * Progress is saved in `prefs.onboarding` ({ step, done_at, skipped }) on every chapter change, so it resumes on any
 * device. Esc or "Skip for now" skips it; a replay (the Me sheet, Help Desk) starts at chapter 1.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import Stepper, { Step } from "@/components/ui/motion/Stepper";
import SpecularButton from "@/components/ui/motion/SpecularButton";
import AuroraBackdrop from "@/components/ui/motion/AuroraBackdrop";
import { api } from "@/lib/api";
import { CHAPTERS } from "@/lib/arrival";
import { useAuth } from "@/lib/auth";
import { useScrollLock } from "@/lib/scrollLock";
import { useFocusTrap } from "@/lib/focusTrap";
import { useTour } from "@/lib/tour";
import { ChapterDay, ChapterPermissions, ChapterTour, ChapterWelcome, ChapterYours } from "./chapters";
import { toast } from "sonner";

export default function Onboarding({ initialStep = 1, replay = false, onClose }) {
  const { user, mergePrefs } = useAuth();
  const { start: startTour } = useTour();
  const [step, setStep] = useState(initialStep);
  const closed = useRef(false);
  useScrollLock(true);

  const save = useCallback((patch, extra = {}) => {
    const ob = { ...(user?.prefs?.onboarding || {}), ...patch };
    mergePrefs({ onboarding: ob, ...extra });
    // a failed save keeps this session going (the client already moved on); say so, since it would ask again next time
    return api.patch("/auth/me/prefs", { onboarding: patch, ...extra }).catch(() => {
      toast.error("Couldn't save your progress. Getting started may show again next time you sign in.", { id: "onboarding-save" });
    });
  }, [user, mergePrefs]);

  // the chapter it opened on counts as reached (a replay starts over at 1)
  useEffect(() => { save({ step: initialStep }); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const layer = useRef(null);
  useFocusTrap(layer, true, { initial: "root" });  // aria-modal: Tab stays in the chapters, "Skip for now" included
  const go = (n) => {
    setStep(n);
    save({ step: n });
    if (layer.current) layer.current.scrollTop = 0;  // each chapter starts at its heading
  };
  const close = (patch, extra) => {
    if (closed.current) return;
    closed.current = true;
    save(patch, extra);
    onClose();
  };
  const skip = () => close({ step, ...(replay ? {} : { skipped: true }) }, { tour_done: "1" });
  const finish = (tour) => {
    close({ step: CHAPTERS, done_at: new Date().toISOString(), skipped: false }, tour ? {} : { tour_done: "1" });
    if (tour) setTimeout(() => startTour({ trimmed: true }), 60);
  };

  useEffect(() => {
    const onKey = (e) => {
      if (e.key !== "Escape" || e.defaultPrevented) return;
      // a select, menu or dialog inside a chapter closes itself first
      if (document.querySelector("[data-glide-menu], [role=dialog][data-state=open]:not([data-testid=onboarding])")) return;
      e.preventDefault();
      skip();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <div ref={layer} role="dialog" aria-modal="true" aria-labelledby="onboarding-title" data-testid="onboarding" data-step={step}
         className="board-glow fixed inset-0 z-[290] outline-none overflow-y-auto overscroll-contain text-white">
      <AuroraBackdrop />
      <div className="relative mx-auto flex min-h-full w-full max-w-2xl flex-col px-4 pb-[max(1.5rem,env(safe-area-inset-bottom))] pt-[max(1rem,env(safe-area-inset-top))] sm:px-6 sm:py-10">
        <header className="mb-4 flex items-center gap-3">
          <img src="/jb-logo.png" alt="" className="h-9 w-9 rounded-full" />
          <p id="onboarding-title" className="min-w-0 flex-1 truncate text-[15px] font-bold">{replay ? "Getting started again" : "Getting started"}</p>
          <button type="button" onClick={skip} data-testid="onboarding-skip"
                  className="inline-flex min-h-11 items-center gap-1.5 rounded-full px-3 text-[14px] font-semibold text-white/70 transition hover:bg-white/[0.08] hover:text-white">
            {replay ? "Close" : "Skip for now"} <X size={15} aria-hidden />
          </button>
        </header>
        <div className="glass rounded-[28px] p-4 sm:p-8">
          <Stepper step={step} onStepChange={go} onFinalStepCompleted={() => finish(true)} aria-label="Onboarding chapters"
                   backButtonText="Back" nextButtonText="Next" completeButtonText="Start the tour"
                   renderNext={({ onClick, label }) => (
                     <SpecularButton onClick={onClick} data-testid="onboarding-next" className="min-h-11 px-6 py-2.5">{label}</SpecularButton>
                   )}>
            <Step title="Welcome"><ChapterWelcome /></Step>
            <Step title="Your day starts here"><ChapterDay /></Step>
            <Step title="Make it yours"><ChapterYours /></Step>
            <Step title="Permissions"><ChapterPermissions /></Step>
            <Step title="Look around"><ChapterTour onFinish={() => finish(false)} /></Step>
          </Stepper>
        </div>
        <p className="mt-4 text-center text-[13px] text-white/50">You can replay this any time from your Me sheet or Help Desk.</p>
      </div>
    </div>
  );
}
