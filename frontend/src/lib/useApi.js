import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorText } from "@/lib/api";

/** GET a resource; returns { data, error, loading, reload }. A null path skips the request.
 * Only the latest request may set state: a slow response for an older path or filter is dropped, so switching tabs
 * or filters quickly never shows the previous selection's data. */
export function useApi(path, params) {
  const key = JSON.stringify(params || {});
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const latest = useRef(0);
  const reload = useCallback(async () => {
    const ticket = ++latest.current;
    if (!path) { setState({ data: null, error: null, loading: false }); return; }
    setState((s) => ({ ...s, loading: true }));
    try {
      const r = await api.get(path, { params: JSON.parse(key) });
      if (ticket === latest.current) setState({ data: r.data, error: null, loading: false });
    } catch (e) {
      if (ticket === latest.current) setState({ data: null, error: errorText(e), loading: false });
    }
  }, [path, key]);
  useEffect(() => { reload(); }, [reload]);
  return { ...state, reload };
}

/** `value`, but only once it has stopped changing for `ms`: search boxes query the server per pause, not per key. */
export function useDebounced(value, ms = 250) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}
