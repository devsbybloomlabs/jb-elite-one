/**
 * Animated List (after React Bits'), as a hook: which rows just arrived at the top of a live list, so they can slide
 * and grow in (class `jb-arrive`, CSS in index.css) while the rest stay put. Rows present on the first render, and
 * older rows added at the bottom by "load more", never animate.
 *
 *   const arrived = useArrivals(items.map((n) => n.id));
 *   <li className={arrived.has(n.id) ? "jb-arrive" : undefined}>
 *
 * Used by the Alerts page and the Home feed (posts that come in live or that you post). Reduced motion: they just appear.
 */
import { useRef } from "react";

export default function useArrivals(ids) {
  const known = useRef(null);
  const fresh = useRef(new Set());
  if (!ids.length) { known.current = null; fresh.current = new Set(); return fresh.current; }
  if (!known.current) { known.current = new Set(ids); return fresh.current; }
  const firstOld = ids.findIndex((id) => known.current.has(id));
  const top = firstOld < 0 ? [] : ids.slice(0, firstOld);
  if (top.some((id) => !known.current.has(id))) fresh.current = new Set([...fresh.current, ...top.filter((id) => !known.current.has(id))]);
  ids.forEach((id) => known.current.add(id));
  return fresh.current;
}
