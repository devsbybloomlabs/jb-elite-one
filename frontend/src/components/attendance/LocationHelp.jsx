/**
 * Plain-language help for location (P17B). `LocationHelpBody` explains why we ask, or exactly how to turn location on
 * for JB Elite One on this device (iOS Safari, the installed iPhone app, Android Chrome, the installed Android app,
 * desktop), or says plainly that the page is not on a secure address. `useLocationGate().ask()` wraps it in a sheet
 * for places that only need one fix (posts): it resolves to the fix, "skip" (carry on without) or null (cancelled).
 */
import { useCallback, useRef, useState } from "react";
import { LocateFixed, LockKeyhole, MapPinOff } from "lucide-react";
import { Button } from "@/components/ui";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { geoPermission, locateChecked, platformInfo } from "@/lib/geo";

const EXPLAINED = "jb_geo_explained";

export function steps(p, reason) {
  const on = reason === "off";
  if (p.ios && p.installed) return [
    "Open the Settings app.",
    "Tap Privacy & Security, then Location Services, and make sure it is on.",
    "Scroll down to JB Elite One and choose While Using the App.",
    "Come back to JB Elite One and tap Try again.",
  ];
  if (p.ios) return [
    "Open the Settings app, then Privacy & Security, then Location Services, and make sure it is on.",
    "Scroll down to Safari Websites and choose While Using the App.",
    "Back in Safari, tap the aA button in the address bar, then Website Settings, then Location, and choose Allow.",
    "Return here and tap Try again.",
  ];
  if (p.android && p.installed) return [
    on ? "Swipe down from the top of the screen and turn Location on." : "Press and hold the JB Elite One icon, then tap App info.",
    "Tap Permissions, then Location, and choose Allow only while using the app.",
    "Come back to JB Elite One and tap Try again.",
  ];
  if (p.android) return [
    "Swipe down from the top of the screen and make sure Location is on.",
    "In Chrome, tap the icon at the left of the address bar, then Permissions, then Location, and choose Allow.",
    "If you do not see it: Chrome menu, Settings, Site settings, Location, and allow this site.",
    "Return here and tap Try again.",
  ];
  return [
    "Click the icon at the left of the address bar, then Site settings.",
    "Set Location to Allow.",
    "Make sure location is on for this computer, then tap Try again.",
  ];
}

const COPY = {
  explain: { icon: LocateFixed, title: "Add where you are?", lead: "JB Elite One uses your location to show where this was done. Your browser will ask for permission next. You can say no and carry on." },
  insecure: { icon: LockKeyhole, title: "Camera and location need the secure address" },
  unsupported: { icon: MapPinOff, title: "This device cannot share a location", lead: "The browser has no location service. Use the phone's own browser, or carry on without it." },
  denied: { icon: MapPinOff, title: "Location is blocked for JB Elite One", lead: "Turn it on and allow it for this site, then try again." },
  off: { icon: MapPinOff, title: "Location is switched off on this phone", lead: "Turn location on and allow it for this site, then try again." },
  timeout: { icon: LocateFixed, title: "We could not find you yet", lead: "A clear view of the sky helps. Move near a window or step outside, then try again." },
};

/** The explanation itself, without actions. Shown inside a sheet or inline in the clock-in sheet. */
export function LocationHelpBody({ reason }) {
  const p = platformInfo();
  const c = COPY[reason] || COPY.timeout;
  const Icon = c.icon;
  const list = reason === "denied" || reason === "off" ? steps(p, reason) : null;
  return (
    <div role="status" className="rounded-2xl bg-inset p-4 text-white" data-testid={`location-help-${reason}`}>
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-amber-400/15 text-amber-300"><Icon size={18} aria-hidden /></span>
        <div className="min-w-0">
          <p className="text-[16px] font-semibold leading-snug">{c.title}</p>
          {reason === "insecure" ? (
            <p className="mt-1 text-[14px] leading-relaxed text-white/75">
              You opened JB Elite One at <span className="font-semibold text-white">{`${p.protocol}//${p.host}`}</span>. Browsers only share the camera and location with pages on a secure (https) address. Open the app at its secure address and try again. Until then you can add a photo from your camera app.
            </p>
          ) : <p className="mt-1 text-[14px] leading-relaxed text-white/75">{c.lead}</p>}
        </div>
      </div>
      {list && (
        <ol className="mt-3 grid gap-2 pl-1">
          {list.map((s, i) => (
            <li key={s} className="flex gap-3 text-[14px] leading-snug text-white/85">
              <span aria-hidden className="mt-px grid h-5 w-5 shrink-0 place-items-center rounded-full bg-white/10 text-[12px] font-bold">{i + 1}</span>
              <span>{s}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

/** A sheet around the body with Try again / Continue / Skip. */
function GateSheet({ req, onRetry, onSkip, onCancel }) {
  const explain = req?.reason === "explain";
  const unfixable = req?.reason === "insecure" || req?.reason === "unsupported";
  return (
    <AdaptiveSheet z={80} open={!!req} onOpenChange={(o) => !o && onCancel()} title={explain ? "Location" : "Location is needed"}
      description={req?.subject}
      footer={req && (
        <div className="flex flex-col gap-2">
          {!unfixable && <Button type="button" onClick={onRetry} className="h-12 w-full text-[16px]">{explain ? "Continue" : "Try again"}</Button>}
          {req.skipLabel && <Button type="button" variant={unfixable ? "primary" : "ghost"} onClick={onSkip} className={unfixable ? "h-12 w-full text-[16px]" : "w-full"}>{req.skipLabel}</Button>}
          <Button type="button" variant="ghost" onClick={onCancel} className="w-full">Cancel</Button>
        </div>
      )}>
      {req && <LocationHelpBody reason={req.reason} />}
    </AdaptiveSheet>
  );
}

/**
 * `const [gate, ui] = useLocationGate()`; render `{ui}` once. `await gate({ skipLabel, subject })` resolves to a fix
 * `{ lat, lng, accuracy_m }`, "skip" or null. Without `skipLabel` there is no way to carry on without a location.
 */
export function useLocationGate() {
  const [req, setReq] = useState(null);
  const pending = useRef(null);
  const settle = useCallback((v) => { const f = pending.current; pending.current = null; setReq(null); f?.(v); }, []);

  const attempt = useCallback(async (opts) => {
    try {
      const g = await locateChecked();
      localStorage.setItem(EXPLAINED, "1");
      settle(g);
    } catch (e) {
      setReq({ ...opts, reason: e.reason || "timeout", retry: () => attempt(opts) });
    }
  }, [settle]);

  const gate = useCallback((opts = {}) => new Promise((resolve) => {
    pending.current = resolve;
    (async () => {
      const perm = await geoPermission();
      const first = (perm === "prompt" || perm === "unknown") && window.isSecureContext && !localStorage.getItem(EXPLAINED);
      if (first) { setReq({ ...opts, reason: "explain", retry: () => { setReq(null); attempt(opts); } }); return; }
      attempt(opts);
    })();
  }), [attempt]);

  const ui = <GateSheet req={req} onRetry={() => req?.retry()} onSkip={() => settle("skip")} onCancel={() => settle(null)} />;
  return [gate, ui];
}
