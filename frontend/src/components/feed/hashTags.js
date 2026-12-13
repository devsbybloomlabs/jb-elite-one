/** Ziptag typing helpers shared by the composers and the comment box: tag search and the "#word" at the caret. */
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useDebounced } from "@/lib/useApi";

export function useTagSearch(q, type) {
  const dq = useDebounced(q, 200);
  const [items, setItems] = useState([]);
  useEffect(() => {
    let live = true;
    if (dq == null || (type !== "activity" && dq.trim().length < 2)) { setItems([]); return undefined; }
    api.get("/activity/tags", { params: { q: dq, type, limit: 6 } })
      .then((r) => live && setItems(r.data.items)).catch(() => live && setItems([]));
    return () => { live = false; };
  }, [dq, type]);
  return items;
}

export function hashAt(text, caret) {
  if (caret < 0) return null;  // Escape closed the suggestions until the next keystroke
  const m = /(?:^|\s)#([A-Za-z0-9_]*)$/.exec(text.slice(0, caret));
  return m ? m[1] : null;
}
