/**
 * Route transitions with an exit (P21 H2). The app's router: React Router's BrowserRouter, plus one thing. When a
 * navigation moves to another module (the first path segment changes, as `useRouteEnter` always judged it), the page
 * content fades out while the new page rises in. Sub-tab switches, filter changes in the query string and Back/Forward
 * never animate.
 *
 * It uses the View Transitions API, so the leaving page is a picture of the old content, never a second copy of the
 * DOM: tests and screen readers only ever see one page, and nothing shifts the layout. Only the element marked
 * `data-route-content` (AppShell's content column) takes part; the bars and the sidebar stay still (index.css).
 *
 *   Full   120 ms fade out, 240 ms rise in (8 px)
 *   Light  one 120 ms cross-fade, no travel
 *   Off    no transition at all (`document.getAnimations()` stays empty)
 *
 * Where the browser has no View Transitions (older Firefox), AppShell's GSAP enter (`useRouteEnter`) still fades the new
 * page in, without an exit. A lazy page that takes longer than ~300 ms to load is shown without the transition rather
 * than holding the old picture on screen.
 */
import { startTransition, useCallback, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Router, UNSAFE_createBrowserHistory as createBrowserHistory } from "react-router-dom";
import { effectsLevel } from "@/lib/effects";

const section = (pathname) => String(pathname || "").split("/")[1] || "";
const HOLD_MS = 300;

/** Whether a navigation from `from` to `to` gets the page transition. */
export function shouldAnimate(from, to, action, doc = typeof document !== "undefined" ? document : null) {
  if (!doc || typeof doc.startViewTransition !== "function") return false;
  if (action === "POP") return false;                       // Back and Forward: the phone's own swipe already animates
  if (effectsLevel() === "off" || doc.visibilityState === "hidden") return false;
  if (doc.body?.dataset?.jbLock) return false;               // an overlay is open; it closes on its own
  return section(from?.pathname) !== section(to?.pathname);
}

/** True while a page transition runs (AppShell skips its GSAP enter then). */
export const routeTransitionRunning = () => typeof document !== "undefined" && document.documentElement.hasAttribute("data-route-transition");

export default function TransitionRouter({ basename, children }) {
  const historyRef = useRef(null);
  if (historyRef.current == null) historyRef.current = createBrowserHistory({ v5Compat: true });
  const history = historyRef.current;
  const [state, setStateImpl] = useState({ action: history.action, location: history.location });
  const current = useRef(state);
  const committed = useRef(null);  // resolves the view transition's update once React has drawn the new page

  const setState = useCallback((next) => {
    const from = current.current.location;
    current.current = next;
    if (!shouldAnimate(from, next.location, next.action)) {
      startTransition(() => setStateImpl(next));
      return;
    }
    const root = document.documentElement;
    root.setAttribute("data-route-transition", "");
    let vt;
    try {
      vt = document.startViewTransition(() => new Promise((resolve) => {
        const done = () => { committed.current = null; resolve(); };
        committed.current = done;
        // a lazy page still loading: let the transition finish on the old picture and show the page when it is ready
        setTimeout(done, HOLD_MS);
        startTransition(() => setStateImpl(next));
      }));
    } catch {
      root.removeAttribute("data-route-transition");
      flushSync(() => setStateImpl(next));
      return;
    }
    vt.ready?.catch(() => {});  // a transition skipped by the next navigation is not an error
    vt.finished.catch(() => {}).then(() => { if (current.current === next) root.removeAttribute("data-route-transition"); });
  }, []);

  useLayoutEffect(() => history.listen(setState), [history, setState]);
  // the new page is in the DOM: let the view transition capture it
  useLayoutEffect(() => { committed.current?.(); }, [state]);

  return (
    <Router basename={basename} location={state.location} navigationType={state.action} navigator={history}>
      {children}
    </Router>
  );
}
