/**
 * Geo-tagged clock-in (P11.1, Squadzip reference): a live camera photo with the device location, stamped with the
 * name, time, place and GPS accuracy. The stamp is burned into the JPEG so the picture carries its own proof.
 *
 * P17B: the sheet explains location before the browser asks, shows exactly how to turn it on when it is blocked or
 * the device location is off (with Try again), says plainly when the page is not on a secure address (no camera or
 * location there), and offers the phone's camera / file picker as the photo fallback. "Clock in without location" is
 * offered only when the `attendance_capture` rule does not require a location for the role.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Camera, Check, MapPin, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { geoPermission, locateChecked, platformInfo } from "@/lib/geo";
import { Button } from "@/components/ui";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { LocationHelpBody } from "@/components/attendance/LocationHelp";
import { sendOrQueue } from "@/lib/offline";
import { confirmItsYou, isReauthError, stepUpHeaders } from "@/lib/stepup";
import { cue } from "@/lib/haptics";

const LOW_ACCURACY_M = 150;

function stampLines({ name, at, geo, place }) {
  const when = new Intl.DateTimeFormat("en-PH", { dateStyle: "medium", timeStyle: "short" }).format(at);
  // P23: the place in words when it is known (office, customer, address), else the coordinates
  const where = geo ? `${place || `${geo.lat.toFixed(5)}, ${geo.lng.toFixed(5)}`} · accuracy ${geo.accuracy_m} m` : "Location not available";
  return [name, when, where];
}

/** Draw the source (video frame or image) into a 4:3 JPEG with a stamp band at the bottom. */
async function stamped(source, lines) {
  const w = 960, h = 720;
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const g = c.getContext("2d");
  const sw = source.videoWidth || source.naturalWidth || source.width;
  const sh = source.videoHeight || source.naturalHeight || source.height;
  const scale = Math.max(w / sw, h / sh);
  g.drawImage(source, (w - sw * scale) / 2, (h - sh * scale) / 2, sw * scale, sh * scale);
  g.fillStyle = "rgba(0,0,0,0.62)";
  g.fillRect(0, h - 112, w, 112);
  g.fillStyle = "#ffffff";
  g.font = "600 30px Manrope, system-ui, sans-serif";
  g.fillText(lines[0], 24, h - 72);
  g.font = "400 24px Manrope, system-ui, sans-serif";
  g.fillText(`${lines[1]}  ·  ${lines[2]}`, 24, h - 32);
  return new Promise((res) => c.toBlob((b) => res(b), "image/jpeg", 0.85));
}

export default function ClockDialog({ open, onOpenChange, action = "in", user, photoRequired, onDone, privacy, note,
  fenceReasonRequired = true, locationRequired = false, stepUp = "", reauth, eodSeen = false }) {
  const [agreed, setAgreed] = useState(false);
  const [fence, setFence] = useState(null);   // { fenced, inside, fence: {name} } from the geofence check
  const [reason, setReason] = useState("");
  const needAck = privacy && !privacy.accepted;
  const video = useRef(null);
  const stream = useRef(null);
  const fileRef = useRef(null);
  const [live, setLive] = useState(false);
  const [camBlocked, setCamBlocked] = useState(false);
  const [blob, setBlob] = useState(null);
  const [preview, setPreview] = useState(null);
  const [geo, setGeo] = useState(null);
  const [locReason, setLocReason] = useState(null);   // explain | insecure | unsupported | denied | off | timeout | null
  const [locating, setLocating] = useState(false);
  const [skipLoc, setSkipLoc] = useState(false);
  const [busy, setBusy] = useState(false);
  const [noFace, setNoFace] = useState(false);   // the device's face detector saw no face in the photo (P18C)
  const [faceOk, setFaceOk] = useState(false);   // "Use anyway" was chosen
  const [place, setPlace] = useState(null);      // P23: where the fix is, in words, shown before submitting
  const [source, setSource] = useState(null);    // "live" (the in-app camera) or "file"
  const [saved, setSaved] = useState(null);      // P23: what was recorded, shown before the sheet closes
  const secure = typeof window !== "undefined" && window.isSecureContext;
  const canSkipLoc = action === "out" || !locationRequired;

  const stop = useCallback(() => { stream.current?.getTracks().forEach((t) => t.stop()); stream.current = null; setLive(false); }, []);

  const start = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) return;
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: 1280, height: 960 }, audio: false });
      if (video.current) { video.current.srcObject = stream.current; await video.current.play(); }
      setLive(true);
      setCamBlocked(false);
    } catch (e) {
      setLive(false); // no camera permission: the picker below still works
      setCamBlocked(e?.name === "NotAllowedError" || e?.name === "SecurityError");
    }
  }, []);

  /** One exact fix. The approximate (cached) fix is shown first, only when the permission is already granted. */
  const locate = useCallback(async () => {
    setLocReason(null); setLocating(true); setSkipLoc(false);
    try {
      const g = await locateChecked();
      localStorage.setItem("jb_geo_explained", "1");
      setGeo({ ...g, approx: false, source: "browser" });
    } catch (e) {
      setLocReason(e.reason || "timeout");
    } finally {
      setLocating(false);
    }
  }, []);

  useEffect(() => {
    if (!open) { stop(); setNoFace(false); setFaceOk(false); setBlob(null); setPreview(null); setGeo(null); setLocReason(null); setSkipLoc(false); setFence(null); setReason(""); setCamBlocked(false); setPlace(null); setSource(null); setSaved(null); return undefined; }
    let alive = true;
    start();
    (async () => {
      if (!window.isSecureContext) { setLocReason("insecure"); return; }
      if (!navigator.geolocation) { setLocReason("unsupported"); return; }
      const perm = await geoPermission();
      if (!alive) return;
      if (perm === "denied") { setLocReason("denied"); return; }
      if (perm === "granted") {
        // approximate first (a cached fix shown at once), then the exact one replaces it (P13b)
        navigator.geolocation.getCurrentPosition((p) => alive && setGeo((g) => g || { lat: p.coords.latitude, lng: p.coords.longitude,
          accuracy_m: Math.round(p.coords.accuracy || 0), approx: true, source: "last_known" }), () => {}, { maximumAge: 600000, timeout: 3000, enableHighAccuracy: false });
        locate();
        return;
      }
      setLocReason("explain"); // not asked yet: say why before the browser asks
    })();
    return () => { alive = false; stop(); };
  }, [open, start, stop, locate]);

  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview]);

  // am I inside my office or site area? Asked once an exact fix arrives, only when clocking in (P13b rules)
  useEffect(() => {
    if (!open || action !== "in" || !geo || geo.approx) return;
    api.post("/geofences/check", { lat: geo.lat, lng: geo.lng, accuracy_m: geo.accuracy_m }).then((r) => setFence(r.data)).catch(() => {});
  }, [open, action, geo]);
  // SOP: "verify that the displayed location is correct": the place in words for the exact fix (in and out)
  useEffect(() => {
    if (!open || !geo || geo.approx) return undefined;
    let alive = true;
    api.post("/geofences/place", { lat: geo.lat, lng: geo.lng, accuracy_m: geo.accuracy_m }).then((r) => alive && setPlace(r.data?.place || null)).catch(() => {});
    return () => { alive = false; };
  }, [open, geo]);
  const outside = action === "in" && fence?.fenced && fence.inside === false;
  const needReason = outside && fenceReasonRequired;

  const keep = async (source, from = "live") => {
    setSource(from);
    const b = await stamped(source, stampLines({ name: user?.name || "", at: new Date(), geo, place }));
    setBlob(b);
    setPreview(URL.createObjectURL(b));
    stop();
    setNoFace(false); setFaceOk(false);
    // P18C: ask the browser's face detector (where it has one) whether a face is in the picture; no detector, no check
    if (action === "in" && typeof window !== "undefined" && "FaceDetector" in window) {
      try {
        const faces = await new window.FaceDetector({ fastMode: true, maxDetectedFaces: 1 }).detect(source);
        if (!faces.length) setNoFace(true);
      } catch { /* detector failed: carry on without the check */ }
    }
  };

  const snap = () => video.current && keep(video.current);
  const fromFile = (f) => {
    if (!f) return;
    const img = new Image();
    img.onload = () => { keep(img, "file"); URL.revokeObjectURL(img.src); };
    img.src = URL.createObjectURL(f);
  };
  const retake = () => { setBlob(null); setPreview(null); setNoFace(false); setFaceOk(false); start(); };

  const noLocation = !geo && !skipLoc;
  const mustWaitForLocation = action === "in" && locationRequired && !geo;
  // clocking in needs an answer about location first: a fix, or an explicit "without location" (when the role allows it)
  const faceBlocked = noFace && !faceOk;
  const blocked = (photoRequired && !blob) || faceBlocked || (needAck && !agreed) || (needReason && !reason.trim()) || mustWaitForLocation
    || (action === "in" && noLocation);

  const submit = async () => {
    if (photoRequired && !blob) { toast.error(`Take a photo to clock ${action}.`); return; }
    if (mustWaitForLocation) { toast.error("Turn on location to clock in. Your role clocks in with its location."); return; }
    if (needAck && !agreed) { toast.error("Read the privacy notice and tick the box to continue."); return; }
    if (needReason && !reason.trim()) { toast.error("Add a reason: you are outside your office or site area."); return; }
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("action", action);
      fd.append("via", "web");
      if (geo) { fd.append("lat", geo.lat); fd.append("lng", geo.lng); fd.append("accuracy_m", geo.accuracy_m); }
      if (blob) fd.append("photo", blob, `clock-${action}.jpg`);
      fd.append("captured_at", new Date().toISOString());  // kept if this waits offline
      if (privacy?.version) fd.append("privacy_ack", privacy.version);
      if (geo?.source) fd.append("source", geo.source);
      if (!geo && locReason === "denied") fd.append("permission", "denied");
      if (reason.trim()) fd.append("reason", reason.trim());
      if (blob && source) fd.append("photo_source", source);
      if (eodSeen) fd.append("eod_seen", "true");
      // P22: the "Confirm it's you" token from before this sheet opened (kept in the form too, for the offline outbox)
      const send = (tok) => {
        fd.delete("step_up");
        if (tok) fd.append("step_up", tok);
        return sendOrQueue({ label: action === "in" ? "Clock in" : "Clock out", path: "/hr/me/clock", kind: "clock", local: { action },
          form: fd, headers: stepUpHeaders(tok) });
      };
      let r;
      try {
        r = await send(stepUp);
      } catch (e) {
        if (!isReauthError(e)) throw e;
        const again = await confirmItsYou({ purpose: "clock", passkeys: reauth?.passkeys,
          title: action === "in" ? "Confirm it's you to clock in" : "Confirm it's you to clock out" });
        if (again === null) return;
        r = await send(again);
      }
      // SOP: "verify that the clock-in was successfully recorded": show what was saved, then Done closes the sheet
      if (r.queued) setSaved({ queued: true, at: new Date().toISOString(), place, preview });
      else {
        cue("clock");
        setSaved({ at: r.data?.[action === "in" ? "time_in" : "time_out"], place: r.data?.clock_geo?.place || place, preview });
      }
      onDone?.();
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const vague = geo && geo.accuracy_m > LOW_ACCURACY_M;
  const p = platformInfo();
  const showHelp = locReason && !skipLoc && !(geo && !geo.approx);
  const unfixable = locReason === "insecure" || locReason === "unsupported";
  const label = action === "in" ? "Clock in" : "Clock out";

  if (saved) {
    const when = saved.at ? new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(saved.at)) : "";
    return (
      <AdaptiveSheet open={open} onOpenChange={onOpenChange} title={saved.queued ? "Saved offline" : action === "in" ? "Clocked in" : "Clocked out"}
        description={saved.queued ? `Your clock-${action} will send with this time when you are back online.` : "This is what was recorded."}
        footer={<Button type="button" onClick={() => onOpenChange(false)} className="h-12 w-full text-[16px]" data-testid="clock-done">Done</Button>}>
        <div className="flex gap-4 pb-4" data-testid="clock-recorded">
          {saved.preview && <img src={saved.preview} alt="You, stamped with the time and place" className="h-24 w-32 shrink-0 rounded-xl object-cover" />}
          <div className="min-w-0 space-y-1">
            <p className="flex items-center gap-2 text-[22px] font-bold text-white"><Check size={20} aria-hidden className="text-jb" /> {when}</p>
            {saved.place && <p className="flex items-center gap-1.5 text-[15px] text-white/80"><MapPin size={14} aria-hidden /> {saved.place}</p>}
            {!saved.place && <p className="text-[14px] text-white/60">No location was saved.</p>}
          </div>
        </div>
      </AdaptiveSheet>
    );
  }

  return (
    <AdaptiveSheet open={open} onOpenChange={onOpenChange} title={label}
      description={photoRequired ? `Take a photo where you are. Your role clocks ${action} with a photo and your location.`
        : `Add a photo if you like. Your location is saved with the clock-${action}.`}
      footer={(
        <div className="flex flex-col gap-2">
          <Button type="button" onClick={submit} busy={busy} disabled={blocked} className="h-12 w-full text-[16px]" data-testid="clock-submit">{label}</Button>
          <Button type="button" variant="ghost" onClick={() => onOpenChange(false)} className="w-full">Cancel</Button>
        </div>
      )}>
      <div className="space-y-4 pb-4">
        {note && !/outside/i.test(note) && <p role="status" className="rounded-xl bg-inset p-3 text-[14px] text-white/85">{note}</p>}

        {/* location: why, how to turn it on, or the fix */}
        {showHelp && (
          <div className="space-y-2">
            <LocationHelpBody reason={locReason} />
            <div className="flex flex-wrap gap-2">
              {!unfixable && <Button type="button" onClick={locate} busy={locating}>{locReason === "explain" ? "Allow location" : "Try again"}</Button>}
              {canSkipLoc && <Button type="button" variant="ghost" onClick={() => setSkipLoc(true)} data-testid="clock-no-location">{action === "in" ? "Clock in without location" : "Clock out without location"}</Button>}
            </div>
            {!canSkipLoc && <p className="text-[13px] text-white/60">Your role clocks in with its location, so this step cannot be skipped.</p>}
          </div>
        )}

        <div className="overflow-hidden rounded-xl bg-black">
          {preview ? <img src={preview} alt="You at clock-in, stamped with time and location" className="aspect-[4/3] max-h-[38dvh] w-full object-cover lg:max-h-none" />
            : <video ref={video} playsInline muted aria-label="Camera preview" className={`aspect-[4/3] max-h-[38dvh] w-full -scale-x-100 object-cover lg:max-h-none ${live ? "" : "hidden"}`} />}
          {!preview && !live && (
            <div className="grid aspect-[4/3] max-h-[38dvh] place-items-center p-6 text-center text-[14px] leading-relaxed text-white/75 lg:max-h-none">
              {photoRequired ? (!secure ? "The camera needs the secure app address (https). Open the app from its usual address to clock with a photo."
                : camBlocked ? `The camera is blocked for this site. Allow the camera in ${p.ios ? "Settings, then Safari, then Camera" : "the site settings (the camera icon in the address bar)"}, then tap Try again.`
                  : "The camera did not open. Close other apps using the camera, then tap Try again.")
                : !secure ? "The live camera needs the secure app address. Use the button below to take a photo with your camera app."
                : camBlocked ? `The camera is blocked for this site. Allow the camera in ${p.ios ? "Settings, then Safari, then Camera" : "the site settings"}, or take a photo with your camera app below.`
                  : "The camera did not open here. Use the button below to take or choose a photo."}
            </div>
          )}
        </div>
        {preview && faceBlocked && (
          <div role="alert" className="rounded-xl bg-amber-400/10 p-3 text-[14px] text-amber-200" data-testid="no-face">
            <p>We could not see a face in this photo. Retake it facing the camera in good light.</p>
            <button type="button" onClick={() => setFaceOk(true)} className="mt-2 min-h-11 text-[14px] font-semibold underline underline-offset-2">Use anyway</button>
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2">
          {!preview && live && (
            <button type="button" onClick={snap} className="inline-flex h-11 items-center gap-2 rounded-full bg-jb px-5 text-[15px] font-semibold text-black transition active:scale-[0.97]">
              <Camera size={16} aria-hidden /> Take photo
            </button>
          )}
          {/* P23: a required photo is taken with the live camera only (SOP: the in-app camera, never a gallery picture) */}
          {!preview && !photoRequired && (
            <button type="button" onClick={() => fileRef.current?.click()}
              className={`inline-flex h-11 items-center rounded-full px-4 text-[14px] font-semibold ${live ? "text-white/75 hover:bg-white/[0.06] hover:text-white" : "bg-jb text-black"}`}>
              {live ? "Use the phone camera instead" : "Take or choose a photo"}
            </button>
          )}
          {!preview && !live && photoRequired && secure && (
            <button type="button" onClick={start} className="inline-flex h-11 items-center gap-2 rounded-full bg-jb px-5 text-[15px] font-semibold text-black transition active:scale-[0.97]">
              <RotateCcw size={15} aria-hidden /> Try again
            </button>
          )}
          {preview && (
            <button type="button" onClick={retake} className="inline-flex h-11 items-center gap-2 rounded-full px-4 text-[14px] font-semibold text-white/75 hover:bg-white/[0.06] hover:text-white">
              <RotateCcw size={15} aria-hidden /> Retake
            </button>
          )}
          <input ref={fileRef} type="file" accept="image/*" capture="user" hidden data-testid="clock-photo-file" onChange={(e) => { fromFile(e.target.files?.[0]); e.target.value = ""; }} />
        </div>

        <p className={`flex items-center gap-1.5 text-[13px] ${vague ? "text-amber-300" : "text-white/60"}`} aria-live="polite">
          <MapPin size={14} aria-hidden className="shrink-0" />
          {geo ? `${geo.approx ? "Approximate" : "Exact"} location · accuracy ${geo.accuracy_m} m${vague ? ". That is vague; move near a window or outside if you can." : ""}`
            : skipLoc ? "No location will be saved with this clock-in."
              : locating ? "Finding your location"
                : noLocation && locReason ? "No location yet" : "Location comes after you allow it"}
        </p>
        {place && (
          <p className="flex items-center gap-1.5 text-[15px] font-semibold text-white" data-testid="clock-place">
            <MapPin size={15} aria-hidden className="shrink-0 text-jb" /> {place}
          </p>
        )}
        {fence?.fenced && action === "in" && (
          <p className={`text-[13px] ${outside ? "text-amber-300" : "text-white/60"}`} data-testid="fence-status">
            {outside ? "You are outside your office or site area." : `Inside ${fence.fence?.name || "your office area"}.`}
          </p>
        )}
        {outside && (
          <label className="block text-[13px] text-white/70">
            {fenceReasonRequired ? "Why are you clocking in here?" : "Reason (optional)"}
            <input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} placeholder="For example: customer visit"
              className="mt-1 w-full rounded-xl bg-inset px-3 py-2.5 text-[16px] text-white outline-none focus:ring-2 focus:ring-jb" />
          </label>
        )}
        <p className="text-[13px] text-white/55">The photo and location are visible to you, HR and management, not your colleagues.</p>
        {needAck && (
          <div className="rounded-xl bg-inset p-3 text-[13px] leading-snug text-white/80" role="group" aria-label="Privacy notice">
            <p className="font-semibold text-white">Privacy notice</p>
            <p className="mt-1">{privacy.text}</p>
            <label className="mt-2 flex min-h-11 items-center gap-2 font-semibold text-white">
              <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} className="h-5 w-5 accent-[#1F99DD]" /> I have read this notice
            </label>
          </div>
        )}
      </div>
    </AdaptiveSheet>
  );
}
