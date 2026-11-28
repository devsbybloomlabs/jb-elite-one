import { useCallback, useEffect, useState } from "react";
import { api, errorText } from "@/lib/api";

/** GET a resource; returns { data, error, loading, reload }. A null path skips the request. */
export function useApi(path, params) {
  const key = JSON.stringify(params || {});
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const reload = useCallback(async () => {
    if (!path) { setState({ data: null, error: null, loading: false }); return; }
    setState((s) => ({ ...s, loading: true }));
    try {
      const r = await api.get(path, { params: JSON.parse(key) });
      setState({ data: r.data, error: null, loading: false });
    } catch (e) {
      setState({ data: null, error: errorText(e), loading: false });
    }
  }, [path, key]);
  useEffect(() => { reload(); }, [reload]);
  return { ...state, reload };
}
