import { useCallback, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Expand, Search, Sparkles, X } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import AceChat, { ACE_TIP } from "@/pages/assistant/AceChat";
import InfoTip from "@/components/ui/InfoTip";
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
  return (
    <>
      <button type="button" onClick={() => openAce()} aria-label="Ask JB AI" aria-keyshortcuts="Control+J Meta+J" data-testid="ace-launcher"
              className="hidden items-center gap-1.5 rounded-full bg-jb/15 px-3 py-1.5 text-xs font-semibold text-jb-soft transition hover:bg-jb/25 lg:flex">
        <Sparkles size={14} aria-hidden /> <span>JB AI</span>
      </button>
      <Spotlight open={open} onOpenChange={hide} title="JB AI" description="Ask JB AI to look things up or prepare an action" testid="ace-modal" tall
                 onOpenAutoFocus={(e) => { e.preventDefault(); document.getElementById("ace-input-modal")?.focus(); }}>
        <div className="flex shrink-0 items-center gap-1 px-4 pb-0 pt-3 sm:px-5 sm:pt-4">
          <span className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-white/55">JB AI <InfoTip text={ACE_TIP} size={13} /></span>
          <span className="ml-auto flex items-center gap-1">
            <button type="button" onClick={() => { setOpen(false); window.dispatchEvent(new CustomEvent("jb:open-search", { detail: { q: "" } })); }}
                    className="inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-[13px] font-semibold text-white/60 transition hover:bg-white/[0.07] hover:text-white active:scale-95">
              <Search size={14} aria-hidden /> Search
            </button>
            <Link to={sid ? `/assistant?s=${sid}` : "/assistant"} onClick={() => setOpen(false)} data-testid="ace-open-full"
                  className="inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-[13px] font-semibold text-white/60 transition hover:bg-white/[0.07] hover:text-white active:scale-95">
              <Expand size={14} aria-hidden /> Open full page
            </Link>
            <button type="button" onClick={() => hide(false)} aria-label="Close" className="grid h-9 w-9 place-items-center rounded-full text-white/60 transition hover:bg-white/[0.07] hover:text-white active:scale-90 sm:h-8 sm:w-8"><X size={18} /></button>
          </span>
        </div>
        <AceChat layout="modal" sessionId={sid} onSession={onSession} initialQuestion={question} sessions={sessions}
                 onPickSession={(id) => setSid(id)} onNavigate={() => setOpen(false)} />
      </Spotlight>
    </>
  );
}
