/** Module behind each guarded top-level path (App.js `<Guard module=...>`). */
const GUARDED = ["sales", "inventory", "purchasing", "logistics", "comms", "support", "field", "finance", "expenses", "hr",
  "service", "intel", "marketing", "admin"];

/** P25 (FLOW2-7): true when this person can open the page a link points at, so a link to a module they lack (a
 *  department head's leave approval linking to People Hub) is not shown as a dead end. Unguarded paths are open. */
export function canOpenPath(path, can) {
  const seg = String(path || "").replace(/^\/+/, "").split(/[/?#]/)[0];
  return !GUARDED.includes(seg) || !!can?.(seg);
}
