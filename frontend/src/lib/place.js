/** Readable place lines for a stored location (P14B). geo = { lat, lng, accuracy_m, near, near_inside, near_m, fence }. */

export const LOW_ACCURACY_M = 150;

export function fmtDistance(m) {
  if (m == null) return "";
  return m >= 1000 ? `${(m / 1000).toFixed(m >= 10000 ? 0 : 1)} km` : `${Math.round(m)} m`;
}

/** "At Makati office", "Near Makati office, 98 m", or rounded coordinates when no office or site is known. */
export function placeLine(geo) {
  if (!geo || geo.lat == null) return "";
  if (geo.near) {
    if (geo.near_inside === true) return `At ${geo.near}`;
    if (geo.near_inside === false) return `Near ${geo.near}, ${fmtDistance(geo.near_m)}`;
    return `Near ${geo.near}`; // older posts: a free-text place such as a customer name
  }
  return `${geo.lat.toFixed(3)}, ${geo.lng.toFixed(3)}`;
}

/** The part after the place: the GPS accuracy, flagged when vague. */
export function accuracyNote(geo) {
  if (geo?.accuracy_m == null) return null;
  const m = Math.round(geo.accuracy_m);
  return { text: `${m} m accuracy${m > LOW_ACCURACY_M ? ", vague fix" : ""}`, vague: m > LOW_ACCURACY_M };
}
