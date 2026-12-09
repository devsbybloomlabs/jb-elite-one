/** One GPS fix from the device for an on-site check-in (field visits, service work orders). */
export function locate() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) { reject(new Error("This device has no location service.")); return; }
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy_m: Math.round(p.coords.accuracy || 0) }),
      (e) => reject(new Error(e.code === 1 ? "Location permission is off. Allow location for this site to check in." : "Could not get your location. Try again outside or near a window.")),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 },
    );
    // the browser's permission prompt doesn't count toward the timeout above
    setTimeout(() => reject(new Error("Still waiting for location. Allow location for this site, then try again.")), 25000);
  });
}

/* ---- P17B: permission-aware location ---- */

/** Where this page runs, so the help can name the right Settings screens. */
export function platformInfo() {
  const ua = navigator.userAgent || "";
  const ios = /iPhone|iPad|iPod/i.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const android = /Android/i.test(ua);
  const installed = !!(window.matchMedia?.("(display-mode: standalone)").matches || navigator.standalone);
  return { ios, android, installed, secure: !!window.isSecureContext, host: window.location.host, protocol: window.location.protocol };
}

/** "granted", "prompt", "denied" or "unknown" (the browser cannot say). Never throws. */
export async function geoPermission(name = "geolocation") {
  try {
    if (!navigator.permissions?.query) return "unknown";
    return (await navigator.permissions.query({ name })).state;
  } catch { return "unknown"; }
}

/** Like `locate`, but rejects with `{ reason }`: insecure, unsupported, denied, off (device location is off), timeout. */
export function locateChecked({ highAccuracy = true } = {}) {
  return new Promise((resolve, reject) => {
    if (!window.isSecureContext) { reject({ reason: "insecure" }); return; }
    if (!navigator.geolocation) { reject({ reason: "unsupported" }); return; }
    let done = false;
    const end = (fn, v) => { if (!done) { done = true; fn(v); } };
    navigator.geolocation.getCurrentPosition(
      (p) => end(resolve, { lat: p.coords.latitude, lng: p.coords.longitude, accuracy_m: Math.round(p.coords.accuracy || 0) }),
      (e) => end(reject, { reason: e.code === 1 ? "denied" : e.code === 2 ? "off" : "timeout" }),
      { enableHighAccuracy: highAccuracy, timeout: 15000, maximumAge: 0 },
    );
    // the permission prompt does not count toward the timeout above
    setTimeout(() => end(reject, { reason: "timeout" }), 30000);
  });
}
