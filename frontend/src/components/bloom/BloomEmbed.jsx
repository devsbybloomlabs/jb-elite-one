// MKT-03: Bloom Engage / Bloom Connect opened inside JB Elite. Generalises the old Connect modal's iframe handling (skeleton while
// loading, timeout to an error state with Retry, always an "Open in new tab" escape) as an inline panel.
// PLT-11: every Bloom view carries the "Powered by Bloom DevLabs" line.
import { useEffect, useRef, useState } from "react";
import { ExternalLink, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useRuntime } from "@/lib/runtimeConfig";

// Connect's real app. The embed may load from a framing-friendly origin saved in Control Room > Integrations (P26A).
export const CONNECT_ORIGIN = "https://app.connect.bybloomlabs.com";
export const ENGAGE_ORIGIN = "https://app.engage.bybloomlabs.com";
const trim = (u) => (u || "").replace(/\/$/, "");

/** Where each product loads from. The saved embed address (Integrations) may point at a framing-friendly origin; "open" is always the real app. */
export function bloomProducts({ engageEmbed, connectEmbed }) {
  return {
    engage: { name: "Bloom Engage", embed: trim(engageEmbed || ENGAGE_ORIGIN), open: ENGAGE_ORIGIN },
    connect: { name: "Bloom Connect", embed: trim(connectEmbed || CONNECT_ORIGIN), open: CONNECT_ORIGIN },
  };
}

// PLAT-12 / SALES-14: Chrome still fires `load` on its own error page when the other side refuses the frame (CSP
// frame-ancestors), so the page cannot tell. The server reads the product's headers first (/marketing/embed-check);
// a refusal shows "couldn't load" at once. When the check cannot answer, no load within this long means "couldn't load".
const LOAD_TIMEOUT_MS = 8000;
const READY_DELAY_MS = 9000; // Bloom's SPAs render (or redirect to sign-in) several seconds after load

export function PoweredBy({ text = "Powered by Bloom DevLabs", className }) {
  return <p className={cn("text-[11px] font-medium text-white/50", className)}>{text}</p>;
}

/** `fill`: grow to the height of the parent (a modal) instead of the inline 60vh panel. */
export default function BloomEmbed({ product, path = "", label, poweredBy, className, fill = false, setup, fallback }) {
  const p = bloomProducts(useRuntime())[product];
  const [state, setState] = useState("loading"); // loading | ready | error
  const [nonce, setNonce] = useState(0);
  const [frameOk, setFrameOk] = useState(null); // null: asking, true: may frame (or unknown), false: refused
  const loaded = useRef(false);
  const openUrl = `${p.open}${path}`;

  useEffect(() => {
    let live = true;
    setState("loading");
    setFrameOk(null);
    loaded.current = false;
    api.get("/marketing/embed-check", { params: { product, origin: window.location.origin }, timeout: 7000 })
      .then((r) => {
        if (!live) return;
        if (r.data?.frameable === false) { setFrameOk(false); setState("error"); } else setFrameOk(true);
      })
      .catch(() => live && setFrameOk(true)); // the check itself failed: try the frame and fall back to the timeout
    const t = setTimeout(() => { if (!loaded.current) setState((s) => (s === "loading" ? "error" : s)); }, LOAD_TIMEOUT_MS);
    return () => { live = false; clearTimeout(t); };
  }, [product, path, nonce]);

  const btn = "hit-44 inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-2.5 py-1.5 text-xs font-semibold text-white/75 transition hover:bg-white/10";
  const title = `${p.name}${label ? ` ${label}` : ""}`;

  return (
    <section aria-label={title} className={cn("card flex flex-col overflow-hidden", className)}>
      <div className="flex flex-wrap items-center gap-2 border-b border-white/[0.06] px-4 py-2.5">
        <div className="min-w-[12rem] flex-1">
          <h2 className="truncate text-sm font-semibold">{title}</h2>
          <PoweredBy text={poweredBy} />
        </div>
        <button type="button" className={btn} onClick={() => setNonce((n) => n + 1)}><RefreshCw size={13} aria-hidden="true" /> Reload</button>
        <a className={btn} href={openUrl} target="_blank" rel="noopener noreferrer"><ExternalLink size={13} aria-hidden="true" /> Open in new tab</a>
      </div>
      <div className={cn("relative bg-inset", fill ? "min-h-0 flex-1" : state === "error" ? "min-h-[180px]" : "h-[60vh] min-h-[360px]")}>
        {state === "loading" && (
          <div className="absolute inset-0 animate-pulse space-y-3 p-6" role="status" aria-busy="true" aria-label={`Loading ${p.name}`}>
            <div className="h-8 w-1/3 rounded-lg bg-ink-800" />
            <div className="h-4 w-2/3 rounded bg-ink-800" />
            <div className="h-4 w-1/2 rounded bg-ink-800" />
            <div className="h-48 rounded-card bg-ink-800" />
          </div>
        )}
        {state === "error" && (
          <div role="alert" className={cn("grid place-items-center p-6 text-center", fill ? "absolute inset-0" : "min-h-[180px]")}>
            <div className="max-w-sm">
              <h3 className="text-base font-semibold">{setup === false ? `${p.name} is not set up yet` : `${p.name} couldn't load here`}</h3>
              <p className="mt-2 text-sm text-white/55">
                {setup === false
                  ? <>No {p.name} key is saved yet. Until an admin adds it (Control Room, Integrations), use the options below.</>
                  : frameOk === false
                  ? <>{p.name} does not allow itself to be shown inside another site. Open it in a new tab, or ask an admin to set a framing-friendly address (Control Room, Integrations).</>
                  : <>It may refuse to be shown inside another site, or need you to sign in. Open it in a new tab, or ask an
                    admin to allow this site (Control Room, Integrations).</>}
              </p>
              <div className="mt-4 flex justify-center gap-2">
                <button type="button" onClick={() => setNonce((n) => n + 1)} className={btn}><RefreshCw size={13} aria-hidden="true" /> Try again</button>
                <a href={openUrl} target="_blank" rel="noopener noreferrer" className="hit-44 rounded-lg bg-jb px-3 py-1.5 text-xs font-semibold text-black">Open in new tab</a>
              </div>
              {fallback}
            </div>
          </div>
        )}
        {frameOk && (
        <iframe
          key={`${product}-${path}-${nonce}`}
          title={title}
          src={`${p.embed}${path}`}
          onLoad={() => { loaded.current = true; setTimeout(() => setState((s) => (s === "loading" ? "ready" : s)), READY_DELAY_MS); }}
          referrerPolicy="strict-origin"
          allow="clipboard-write"
          className={cn("h-full w-full border-0", state === "ready" ? "" : state === "error" && !fill ? "hidden" : "invisible")}
        />)}
      </div>
    </section>
  );
}
