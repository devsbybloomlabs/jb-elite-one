/** "2026-02-10" (or a full ISO timestamp) as "Feb 10, 2026"; "2026-02" as "Feb 2026". Anything else (including nothing) comes back unchanged. */
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function fmtDay(value) {
  if (!value || typeof value !== "string") return value;
  const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?/.exec(value);
  if (!m || +m[2] < 1 || +m[2] > 12) return value;
  return m[3] ? `${MONTHS[+m[2] - 1]} ${+m[3]}, ${m[1]}` : `${MONTHS[+m[2] - 1]} ${m[1]}`;
}

/** A start and end day as one range: "Feb 10, 2026" when they match, else "Feb 10, 2026 to Feb 12, 2026". */
export const fmtRange = (start, end) => (!end || start === end ? fmtDay(start) : `${fmtDay(start)} to ${fmtDay(end)}`);

/** Every ISO day inside a sentence written as "Dec 14, 2026" (timeline lines stored before the server wrote words). */
export const daysInText = (text) => (typeof text === "string" ? text.replace(/\b\d{4}-\d{2}-\d{2}(?:T[\d:.]+(?:Z|[+-]\d{2}:?\d{2})?)?\b/g, (d) => fmtDay(d)) : text);
