import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, RefreshCw, X } from "lucide-react";

export const CONNECT_ORIGIN = "https://app.connect.bybloomlabs.com";
// Where the iframe loads from. Defaults to the real app. Set REACT_APP_CONNECT_EMBED_URL
// to a framing-friendly origin if the real app refuses to be embedded.
const EMBED_URL = (process.env.REACT_APP_CONNECT_EMBED_URL || CONNECT_ORIGIN).replace(/\/$/, "");
const LOAD_TIMEOUT_MS = 30000;
const READY_DELAY_MS = 9000;

export const SECTIONS = [
  { path: "/chats", label: "Chats" },
  { path: "/contacts", label: "Contacts" },
  { path: "/deals", label: "Deals" },
  { path: "/tasks", label: "Tasks" },
];

export default function ConnectModal({ path, onNavigate, onClose }) {
  const idx = Math.max(0, SECTIONS.findIndex((s) => path.startsWith(s.path)));
  const section = SECTIONS[idx];
  const [state, setState] = useState("loading"); // loading | ready | error
  const [nonce, setNonce] = useState(0);
  const dialogRef = useRef(null);
  const returnFocus = useRef(typeof document !== "undefined" ? document.activeElement : null);

  const step = useCallback(
    (d) => {
      const n = SECTIONS[idx + d];
      if (n) onNavigate(n.path);
    },
    [idx, onNavigate]
  );

  // Reset + timeout on every path/retry change.
  useEffect(() => {
    setState("loading");
    const t = setTimeout(() => setState((s) => (s === "loading" ? "error" : s)), LOAD_TIMEOUT_MS);
    return () => clearTimeout(t);
  }, [path, nonce]);

  // Keyboard: Esc, arrows, focus trap. Lock body scroll. Restore focus on close.
  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    dialogRef.current?.focus();
    const opener = returnFocus.current;
    const onKey = (e) => {
      if (e.key === "Escape") return onClose();
      if (e.key === "ArrowLeft") return step(-1);
      if (e.key === "ArrowRight") return step(1);
      if (e.key === "Tab" && dialogRef.current) {
        const f = [...dialogRef.current.querySelectorAll("button:not(:disabled),a[href],iframe")];
        if (!f.length) return;
        const first = f[0], last = f[f.length - 1];
        if (!dialogRef.current.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
        else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
      opener?.focus?.();
    };
  }, [onClose, step]);

  const iconBtn =
    "grid h-9 w-9 place-items-center rounded-lg border border-white/10 bg-white/5 text-white/80 transition hover:bg-white/10 disabled:opacity-30 disabled:hover:bg-white/5";

  return (
    <div
      className="fixed inset-0 z-50 flex items-stretch justify-center bg-black/75 backdrop-blur-sm md:items-center"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="connect-title"
        tabIndex={-1}
        className="rise flex h-[100dvh] w-screen flex-col overflow-hidden bg-ink-950 outline-none md:h-[90vh] md:w-[90vw] md:rounded-card md:border md:border-white/10 md:shadow-2xl"
      >
        <div className="flex items-center gap-2 border-b border-white/10 px-3 py-2.5 sm:px-4">
          <p id="connect-title" className="min-w-0 flex-1 truncate text-sm text-white/50">
            JB Elite / Bloom Connect / <b className="font-semibold text-white">{section.label}</b>
          </p>
          <nav className="hidden items-center gap-1 sm:flex" aria-label="Connect sections">
            {SECTIONS.map((s) => (
              <button
                key={s.path}
                onClick={() => onNavigate(s.path)}
                aria-current={s.path === section.path ? "page" : undefined}
                className={`rounded-lg px-3 py-1.5 text-sm transition ${
                  s.path === section.path ? "bg-jb/20 text-jb-soft" : "text-white/55 hover:bg-white/5 hover:text-white"
                }`}
              >
                {s.label}
              </button>
            ))}
          </nav>
          <span className="w-12 text-center text-xs text-white/40">{idx + 1} / {SECTIONS.length}</span>
          <button className={iconBtn} aria-label="Previous section" disabled={idx === 0} onClick={() => step(-1)}><ChevronLeft size={16} /></button>
          <button className={iconBtn} aria-label="Next section" disabled={idx === SECTIONS.length - 1} onClick={() => step(1)}><ChevronRight size={16} /></button>
          <a className={iconBtn} href={`${CONNECT_ORIGIN}/v2${section.path}`} target="_blank" rel="noopener noreferrer" aria-label="Open in new tab"><ExternalLink size={15} /></a>
          <button className={iconBtn} aria-label="Close" onClick={onClose}><X size={16} /></button>
        </div>

        <div className="relative min-h-0 flex-1 bg-black">
          {state === "loading" && (
            <div className="absolute inset-0 animate-pulse space-y-3 p-6" aria-busy="true">
              <div className="h-8 w-1/3 rounded-lg bg-ink-800" />
              <div className="h-4 w-2/3 rounded bg-ink-800" />
              <div className="h-4 w-1/2 rounded bg-ink-800" />
              <div className="h-64 rounded-card bg-ink-800" />
            </div>
          )}
          {state === "error" && (
            <div role="alert" className="absolute inset-0 grid place-items-center p-6 text-center">
              <div className="max-w-sm">
                <h3 className="text-lg font-semibold">Connect didn't load in the frame</h3>
                <p className="mt-2 text-sm text-white/55">
                  Bloom Connect blocks being embedded on other sites. Open it in a new tab, or point
                  REACT_APP_CONNECT_EMBED_URL at an embeddable origin.
                </p>
                <div className="mt-4 flex justify-center gap-2">
                  <button onClick={() => setNonce((n) => n + 1)} className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/5 px-4 py-2 text-sm hover:bg-white/10"><RefreshCw size={14} />Retry</button>
                  <a href={`${CONNECT_ORIGIN}/v2${section.path}`} target="_blank" rel="noopener noreferrer" className="rounded-lg bg-jb px-4 py-2 text-sm font-semibold text-black">Open in new tab</a>
                </div>
              </div>
            </div>
          )}
          <iframe
            key={`${path}-${nonce}`}
            title={`Bloom Connect ${section.label}`}
            src={`${EMBED_URL}/v2${section.path}`}
            // Connect's SPA takes several seconds after load to render or redirect to its login page.
            onLoad={() => setTimeout(() => setState((s) => (s === "loading" ? "ready" : s)), READY_DELAY_MS)}
            referrerPolicy="strict-origin"
            allow="clipboard-write"
            className={`h-full w-full border-0 ${state === "ready" ? "" : "invisible"}`}
          />
        </div>
      </div>
    </div>
  );
}
