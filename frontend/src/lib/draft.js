/**
 * A form that survives a dropped signal, a reload or a pocketed phone: what is typed is kept on this device under `key`
 * and comes back the next time the form opens. `clear()` after a successful save.
 */
import { useCallback, useEffect, useRef, useState } from "react";

const read = (key, initial) => {
  try { const raw = localStorage.getItem(key); if (!raw) return initial; const v = JSON.parse(raw); return Array.isArray(initial) ? v : { ...initial, ...v }; } catch { return initial; }
};

export function useDraft(key, initial) {
  const [value, setValue] = useState(() => read(key, initial));
  const restored = useRef(JSON.stringify(read(key, initial)) !== JSON.stringify(initial));
  useEffect(() => {
    try {
      if (JSON.stringify(value) === JSON.stringify(initial)) localStorage.removeItem(key); else localStorage.setItem(key, JSON.stringify(value));
    } catch { /* private mode: no draft, the form still works */ }
  }, [key, value]); // eslint-disable-line react-hooks/exhaustive-deps -- initial is a constant per form
  const clear = useCallback(() => { try { localStorage.removeItem(key); } catch { /* ignore */ } restored.current = false; }, [key]);
  return [value, setValue, clear, restored.current];
}
