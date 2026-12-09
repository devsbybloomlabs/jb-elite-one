import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, errorText } from "@/lib/api";
import { isNetworkError } from "@/lib/offline";
import { takePrimed } from "@/lib/prefetch";

const mounted = new Set();
/** Reload every resource the page on screen has loaded (what pulling down on a list page refreshes, P18A). */
export const reloadAllApis = () => Promise.all([...mounted].map((fn) => fn()));

/** GET a resource; returns { data, error, loading, reload }. A null path skips the request.
 * Only the latest request may set state: a slow response for an older path or filter is dropped, so switching tabs
 * or filters quickly never shows the previous selection's data. */
export function useApi(path, params) {
  const key = JSON.stringify(params || {});
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const latest = useRef(0);
  const shown = useRef(null); // which request the data on screen came from
  const reload = useCallback(async () => {
    const ticket = ++latest.current;
    const req = `${path}?${key}`;
    if (!path) { shown.current = null; setState({ data: null, error: null, loading: false }); return; }
    setState((s) => ({ ...s, loading: true }));
    try {
      // P21 G: the welcome may already have fetched this (lib/prefetch.js); a primed answer is used once
      const r = (key === "{}" && (await takePrimed(path))) || await api.get(path, { params: JSON.parse(key) });
      if (ticket === latest.current) { shown.current = req; setState({ data: r.data, error: null, loading: false, stale: false }); }
    } catch (e) {
      if (ticket !== latest.current) return;
      // offline (P20): keep what is on screen for the same request so a queued action never blanks the page
      if (isNetworkError(e) && shown.current === req) setState((s) => ({ ...s, loading: false, stale: true }));
      else { shown.current = null; setState({ data: null, error: errorText(e), loading: false, stale: false }); }
    }
  }, [path, key]);
  useEffect(() => { reload(); }, [reload]);
  useEffect(() => { if (!path) return undefined; mounted.add(reload); return () => mounted.delete(reload); }, [reload, path]);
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

/** A server-paged list (P11.1): GET path with skip/limit, page and size kept in the URL (?page=2&size=50) so back,
 * forward and shared links land on the same page. Filters changing sends you back to page 1. Returns useApi's state
 * plus a `pager` to hand to DataTable. The endpoint must answer { items, total }. */
export function usePagedApi(path, params, { key = "" } = {}) {
  const [search, setSearch] = useSearchParams();
  const pk = `${key}page`, sk = `${key}size`;
  const page = Math.max(1, Number(search.get(pk)) || 1);
  const size = [25, 50, 100].includes(Number(search.get(sk))) ? Number(search.get(sk)) : 25;
  const filters = JSON.stringify(params || {});
  const first = useRef(true);
  const update = useCallback((p, s) => setSearch((cur) => {
    const n = new URLSearchParams(cur);
    if (p > 1) n.set(pk, String(p)); else n.delete(pk);
    if (s !== 25) n.set(sk, String(s)); else n.delete(sk);
    return n;
  }, { replace: true }), [setSearch, pk, sk]);
  useEffect(() => {  // new filters: back to the first page
    if (first.current) { first.current = false; return; }
    update(1, size);
  }, [filters]); // eslint-disable-line react-hooks/exhaustive-deps
  const state = useApi(path, { ...(params || {}), skip: (page - 1) * size, limit: size });
  const pager = { page, size, total: state.data?.total ?? 0, setPage: (p) => update(p, size), setSize: (s) => update(1, s) };
  return { ...state, pager };
}
