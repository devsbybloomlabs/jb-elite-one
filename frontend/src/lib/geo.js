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
