/**
 * Readable place lines for a stored location. geo = { lat, lng, accuracy_m, place, place_kind, place_ref, place_pending,
 * near, near_inside, fence }. `place` is the label the server worked out: "At <office or site>", "At <customer>", a short
 * street address, or rounded coordinates. It is never a distance to the office: field staff work at client sites.
 */

export const LOW_ACCURACY_M = 150;

export function fmtDistance(m) {
  if (m == null) return "";
  return m >= 1000 ? `${(m / 1000).toFixed(m >= 10000 ? 0 : 1)} km` : `${Math.round(m)} m`;
}

const coords = (geo) => `${geo.lat.toFixed(4)}, ${geo.lng.toFixed(4)}`;

/** "At JB Elite Philippines office", "At <customer>", "Ayala Ave, Bel-Air, Makati City", or rounded coordinates. */
export function placeLine(geo) {
  if (!geo || geo.lat == null) return "";
  if (geo.place) return geo.place;
  // rows saved before place labels: say the office only when the person was inside it, never "near" it;
  // otherwise the real point (scripts.backfill_places turns these into addresses)
  if (geo.near && geo.near_inside === true) return `At ${geo.near}`;
  return coords(geo);
}

/** The customer page for a place that is a customer's site, else null. */
export function placeHref(geo) {
  return geo?.place_kind === "customer" && geo.place_ref ? `/sales/customers/${encodeURIComponent(geo.place_ref)}` : null;
}

/** The part after the place: the GPS accuracy, flagged when vague. */
export function accuracyNote(geo) {
  if (geo?.accuracy_m == null) return null;
  const m = Math.round(geo.accuracy_m);
  return { text: `${m} m accuracy${m > LOW_ACCURACY_M ? ", vague fix" : ""}`, vague: m > LOW_ACCURACY_M };
}
