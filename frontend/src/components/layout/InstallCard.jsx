/** Phone only: offers to put JB Elite One on the home screen (P15, BugSmash #2 and #9). See lib/install.js for the rules.
 *  P21 H2: the Install button, the card's one call to action, wears the Star Border (a still ring at Light and Off). */
import { Plus, Share, SquarePlus, X } from "lucide-react";
import { dismissInstall, promptInstall, useInstall } from "@/lib/install";
import StarBorder from "@/components/ui/motion/StarBorder";

const STEPS = [
  { id: "share", icon: Share, text: <>Tap <b>Share</b> at the bottom of Safari</> },
  { id: "add", icon: SquarePlus, text: <>Scroll down and tap <b>Add to Home Screen</b></> },
  { id: "confirm", icon: Plus, text: <>Tap <b>Add</b> in the top corner</> },
];

export default function InstallCard() {
  const { ios, available, dismissed, canPrompt } = useInstall();
  if (!available || dismissed) return null;
  return (
    <section aria-label="Install JB Elite One" data-testid="install-card" className="mb-4 rounded-3xl bg-white/[0.05] p-4 lg:hidden">
      <div className="flex items-start gap-3.5">
        <img src="/icon-192.png" alt="" className="h-14 w-14 shrink-0 rounded-[14px]" />
        <div className="min-w-0 flex-1 pt-0.5">
          <h2 className="text-[17px] font-bold leading-tight">Put JB Elite One on your home screen</h2>
          <p className="mt-1 text-[13px] leading-snug text-white/55">Opens full screen like any other app, and clocking in is one tap away.</p>
        </div>
        <button type="button" onClick={dismissInstall} aria-label="Not now"
                className="-mr-1.5 -mt-1.5 grid h-9 w-9 shrink-0 place-items-center rounded-full text-white/40 transition hover:bg-white/10 hover:text-white active:scale-90">
          <X size={16} />
        </button>
      </div>
      {canPrompt && (
        <StarBorder radius="calc(1rem + 2px)" className="mt-3.5 flex w-full">
          <button type="button" onClick={() => promptInstall()}
                  className="w-full rounded-2xl bg-jb py-3 text-[15px] font-bold text-black transition active:scale-[0.98]">
            Install
          </button>
        </StarBorder>
      )}
      {!canPrompt && ios && (
        <ul className="mt-3.5 flex flex-col gap-1 rounded-2xl bg-white/[0.045] p-1.5">
          {STEPS.map(({ id, icon: Icon, text }) => (
            <li key={id} className="flex items-center gap-3 rounded-xl px-2 py-2 text-[14px] text-white/80">
              <span aria-hidden className="grid h-8 w-8 shrink-0 place-items-center rounded-[10px] bg-jb/15 text-jb-soft"><Icon size={17} strokeWidth={2.1} /></span>
              <span className="min-w-0 flex-1 [&_b]:font-bold [&_b]:text-white">{text}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
