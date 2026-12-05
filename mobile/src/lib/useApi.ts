// Screen data with offline fallback (cached last answer) and pull-to-refresh.
import { useCallback, useEffect, useRef, useState } from "react";
import { cachedGet } from "./outbox";

export function useApi<T = any>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(!!path);
  const [stale, setStale] = useState(false);
  const latest = useRef(0); // only the newest request may set state (path changes, quick refreshes)
  const reload = useCallback(async () => {
    if (!path) return;
    const mine = ++latest.current;
    setLoading(true);
    try {
      const r = await cachedGet<T>(path);
      if (mine !== latest.current) return;
      setData(r.data);
      setStale(r.stale);
      setError(null);
    } catch (e) {
      if (mine !== latest.current) return;
      setError(e instanceof Error ? e.message : "Could not load");
    } finally {
      if (mine === latest.current) setLoading(false);
    }
  }, [path]);
  useEffect(() => { void reload(); }, [reload]);
  return { data, error, loading, stale, reload };
}
