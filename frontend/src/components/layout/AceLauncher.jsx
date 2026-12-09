import { useCallback, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Expand, Sparkles, X } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import AceChat from "@/pages/assistant/AceChat";
import Spotlight from "@/components/layout/Spotlight";

/** Opens JB AI. Pass a question to have it asked straight away (Search hands over this way). */
export const openAce = (q) => window.dispatchEvent(new CustomEvent("jb:open-ace", { detail: { q: typeof q === "string" ? q : "" } }));

/** JB AI as a popup, in the same style as Search: Ctrl or Cmd + J, the top-bar button, the phone's JB AI tab, or a
 *  question handed over from Search. A centred modal on a computer, a full-height sheet on a phone. The full page is
 *  /assistant. The top-bar button shows from the lg breakpoint up; the popup itself is always mounted. */
export default function AceLauncher() {
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  const [sid, setSid] = useState(null);
  const [question, setQuestion] = useState("");
  const [sessions, setSessions] = useState([]);
  const { pathname } = useLocation();
  useEffect(() => { setOpen(false); }, [pathname]);
  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "j") { e.preventDefault(); setOpen((o) => !o); }
    };
    const onOpen = (e) => {
      const q = (e.detail?.q || "").trim();
      if (q) { setSid(null); setQuestion(q); }
      setOpen(true);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("jb:open-ace", onOpen);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("jb:open-ace", onOpen); };
  }, []);

  // earlier chats, offered when the popup opens empty
  useEffect(() => {
    if (!open) return undefined;
    let live = true;
    api.get("/ai/agent/sessions").then((r) => live && setSessions(r.data.items || [])).catch(() => {});
    return () => { live = false; };
  }, [open]);
  const onSession = useCallback((id) => setSid(id), []);
  const hide = (v) => { setOpen(v); if (!v) setQuestion(""); };

  if (!can("ai")) return null;
  const quiet = "grid h-8 w-8 place-items-center rounded-full text-white/55 transition hover:bg-white/[0.07] hover:text-white active:scale-90";
  const actions = (
    <>
      <Link to={sid ? `/assistant?s=${sid}` : "/assistant"} onClick={() => setOpen(false)} data-testid="ace-open-full" aria-label="Open full page" title="Open full page" className={quiet}><Expand size={16} /></Link>
      <button type="button" onClick={() => hide(false)} aria-label="Close" title="Close" className={quiet}><X size={17} /></button>
    </>
  );
  return (
    <>
      <button type="button" onClick={() => openAce()} aria-label="Ask JB AI" aria-keyshortcuts="Control+J Meta+J" data-testid="ace-launcher"
              className="hidden items-center gap-1.5 rounded-full bg-jb/15 px-3 py-1.5 text-xs font-semibold text-jb-soft transition hover:bg-jb/25 lg:flex">
        <Sparkles size={14} aria-hidden /> <span>JB AI</span>
      </button>
      <Spotlight open={open} onOpenChange={hide} title="JB AI" description="Ask JB AI to look things up or prepare an action" testid="ace-modal" tall actions={actions}
                 onOpenAutoFocus={(e) => { e.preventDefault(); document.getElementById("ace-input-modal")?.focus({ preventScroll: true }); }}>
        <AceChat layout="modal" sessionId={sid} onSession={onSession} initialQuestion={question} sessions={sessions}
                 onPickSession={(id) => setSid(id)} onNavigate={() => setOpen(false)}
                 onSearch={(q) => { setOpen(false); window.dispatchEvent(new CustomEvent("jb:open-search", { detail: { q } })); }} />
      </Spotlight>
    </>
  );
}
