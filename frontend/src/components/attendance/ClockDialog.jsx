/**
 * Geo-tagged clock-in (P11.1, Squadzip reference): a live camera photo with the device location, stamped with the
 * name, time, place and GPS accuracy. The stamp is burned into the JPEG so the picture carries its own proof.
 * Falls back to the phone's camera / file picker when the browser gives no live camera.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Camera, MapPin, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { locate } from "@/lib/geo";
import { FormDialog } from "@/components/biz";
import { sendOrQueue } from "@/lib/offline";

const LOW_ACCURACY_M = 150;

function stampLines({ name, at, geo }) {
  const when = new Intl.DateTimeFormat("en-PH", { dateStyle: "medium", timeStyle: "short" }).format(at);
  const where = geo ? `${geo.lat.toFixed(5)}, ${geo.lng.toFixed(5)} · accuracy ${geo.accuracy_m} m` : "Location not available";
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

export default function ClockDialog({ open, onOpenChange, action = "in", user, photoRequired, onDone, privacy, note, fenceReasonRequired = true }) {
  const [agreed, setAgreed] = useState(false);
  const [fence, setFence] = useState(null);   // { fenced, inside, fence: {name} } from the geofence check
  const [reason, setReason] = useState("");
  const needAck = privacy && !privacy.accepted;
  const video = useRef(null);
  const stream = useRef(null);
  const fileRef = useRef(null);
  const [live, setLive] = useState(false);
  const [blob, setBlob] = useState(null);
  const [preview, setPreview] = useState(null);
  const [geo, setGeo] = useState(null);
  const [geoErr, setGeoErr] = useState(null);
  const [busy, setBusy] = useState(false);

  const stop = useCallback(() => { stream.current?.getTracks().forEach((t) => t.stop()); stream.current = null; setLive(false); }, []);

  const start = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) return;
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: 1280, height: 960 }, audio: false });
      if (video.current) { video.current.srcObject = stream.current; await video.current.play(); }
      setLive(true);
    } catch { setLive(false); /* no camera permission: the picker below still works */ }
  }, []);

  useEffect(() => {
    if (!open) { stop(); setBlob(null); setPreview(null); setGeo(null); setGeoErr(null); setFence(null); setReason(""); return undefined; }
    start();
    // approximate first (a cached fix shown at once), then the exact one replaces it (P13b)
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition((p) => setGeo((g) => g || { lat: p.coords.latitude, lng: p.coords.longitude,
        accuracy_m: Math.round(p.coords.accuracy || 0), approx: true, source: "last_known" }), () => {}, { maximumAge: 600000, timeout: 3000, enableHighAccuracy: false });
    }
    locate().then((g) => setGeo({ ...g, approx: false, source: "browser" })).catch((e) => setGeoErr(e.message));
    return stop;
  }, [open, start, stop]);

  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview]);

  // am I inside my office or site area? Asked once an exact fix arrives, only when clocking in (P13b rules)
  useEffect(() => {
    if (!open || action !== "in" || !geo || geo.approx) return;
    api.post("/geofences/check", { lat: geo.lat, lng: geo.lng, accuracy_m: geo.accuracy_m }).then((r) => setFence(r.data)).catch(() => {});
  }, [open, action, geo]);
  const outside = action === "in" && fence?.fenced && fence.inside === false;
  const needReason = outside && fenceReasonRequired;

  const keep = async (source) => {
    const b = await stamped(source, stampLines({ name: user?.name || "", at: new Date(), geo }));
    setBlob(b);
    setPreview(URL.createObjectURL(b));
    stop();
  };

  const snap = () => video.current && keep(video.current);
  const fromFile = (f) => {
    if (!f) return;
    const img = new Image();
    img.onload = () => { keep(img); URL.revokeObjectURL(img.src); };
    img.src = URL.createObjectURL(f);
  };
  const retake = () => { setBlob(null); setPreview(null); start(); };

  const submit = async () => {
    if (photoRequired && !blob) { toast.error("Take a photo to clock in."); return; }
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
      if (reason.trim()) fd.append("reason", reason.trim());
      const r = await sendOrQueue({ label: action === "in" ? "Clock in" : "Clock out", path: "/hr/me/clock", form: fd });
      if (r.queued) toast.message(`Saved offline. Your clock-${action} will send with this time when you are back online.`);
      else toast.success(action === "in" ? "Clocked in" : "Clocked out");
      onOpenChange(false);
      onDone?.();
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const vague = geo && geo.accuracy_m > LOW_ACCURACY_M;
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title={action === "in" ? "Clock in" : "Clock out"}
      description={photoRequired ? "Take a photo where you are. Your role clocks in with a photo and your location." : "Add a photo if you like. Your location is saved with the clock-in."}
      submitLabel={action === "in" ? "Clock in" : "Clock out"} onSubmit={submit} busy={busy} submitDisabled={(photoRequired && !blob) || (needAck && !agreed) || (needReason && !reason.trim())}>
      {note && <p role="status" className="rounded-xl bg-inset p-3 text-[14px] text-white/85">{note}</p>}
      <div className="overflow-hidden rounded-xl bg-black">
        {preview ? <img src={preview} alt="You at clock-in, stamped with time and location" className="aspect-[4/3] w-full object-cover" />
          : <video ref={video} playsInline muted aria-label="Camera preview" className={`aspect-[4/3] w-full -scale-x-100 object-cover ${live ? "" : "hidden"}`} />}
        {!preview && !live && (
          <div className="grid aspect-[4/3] place-items-center p-6 text-center text-[14px] text-white/70">
            The camera did not open here. Use the button below to take or choose a photo.
          </div>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {!preview && live && (
          <button type="button" onClick={snap} className="inline-flex items-center gap-2 rounded-full bg-jb px-5 py-2.5 text-[15px] font-semibold text-black transition active:scale-[0.97]">
            <Camera size={16} aria-hidden /> Take photo
          </button>
        )}
        {!preview && (
          <button type="button" onClick={() => fileRef.current?.click()} className="rounded-full px-4 py-2.5 text-[14px] font-semibold text-white/75 hover:bg-white/[0.06] hover:text-white">
            {live ? "Use the phone camera instead" : "Take or choose a photo"}
          </button>
        )}
        {preview && (
          <button type="button" onClick={retake} className="inline-flex items-center gap-2 rounded-full px-4 py-2.5 text-[14px] font-semibold text-white/75 hover:bg-white/[0.06] hover:text-white">
            <RotateCcw size={15} aria-hidden /> Retake
          </button>
        )}
        <input ref={fileRef} type="file" accept="image/*" capture="user" hidden onChange={(e) => { fromFile(e.target.files?.[0]); e.target.value = ""; }} />
      </div>
      <p className={`flex items-center gap-1.5 text-[13px] ${vague ? "text-amber-300" : "text-white/60"}`}>
        <MapPin size={14} aria-hidden />
        {geo ? `${geo.approx ? "Approximate" : "Exact"} location · accuracy ${geo.accuracy_m} m${vague ? ". That is vague; move near a window or outside if you can." : ""}`
          : geoErr || "Finding your location"}
      </p>
      {fence?.fenced && action === "in" && (
        <p className={`text-[13px] ${outside ? "text-amber-300" : "text-white/60"}`} data-testid="fence-status">
          {outside ? "You are outside your office or site area." : `Inside ${fence.fence?.name || "your office area"}.`}
        </p>
      )}
      {outside && (
        <label className="block text-[13px] text-white/70">
          {fenceReasonRequired ? "Why are you clocking in here?" : "Reason (optional)"}
          <input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} placeholder="For example: customer visit"
            className="mt-1 w-full rounded-xl bg-inset px-3 py-2 text-[15px] text-white outline-none focus:ring-2 focus:ring-jb" />
        </label>
      )}
      <p className="text-[13px] text-white/55">The photo and location are visible to you, HR and management, not your colleagues.</p>
      {needAck && (
        <div className="rounded-xl bg-inset p-3 text-[13px] leading-snug text-white/80" role="group" aria-label="Privacy notice">
          <p className="font-semibold text-white">Privacy notice</p>
          <p className="mt-1">{privacy.text}</p>
          <label className="mt-2 flex items-center gap-2 font-semibold text-white">
            <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} className="accent-[#1F99DD]" /> I have read this notice
          </label>
        </div>
      )}
    </FormDialog>
  );
}
