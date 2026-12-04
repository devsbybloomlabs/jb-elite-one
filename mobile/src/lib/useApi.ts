// Screen data with offline fallback (cached last answer) and pull-to-refresh.
import { useCallback, useEffect, useState } from "react";
import { cachedGet } from "./outbox";

export function useApi<T = any>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(!!path);
  const [stale, setStale] = useState(false);
  const reload = useCallback(async () => {
    if (!path) return;
    setLoading(true);
    try {
      const r = await cachedGet<T>(path);
      setData(r.data);
      setStale(r.stale);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load");
    } finally {
      setLoading(false);
    }
  }, [path]);
  useEffect(() => { void reload(); }, [reload]);
  return { data, error, loading, stale, reload };
}
