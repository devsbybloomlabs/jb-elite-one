import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Expand, Sparkles } from "lucide-react";
import { useAuth } from "@/lib/auth";
import AceChat from "@/pages/assistant/AceChat";
import InfoTip from "@/components/ui/InfoTip";
import { ACE_TIP } from "@/pages/assistant/AceChat";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/shadcn/sheet";

export const openAce = () => window.dispatchEvent(new Event("jb:open-ace"));

/** Top-bar button that opens JB AI in a side panel (Ctrl or Cmd + J, or the phone's bottom bar and account sheet via
 *  openAce()). The full page is /assistant. The button shows from the lg breakpoint up; the panel is always mounted. */
export default function AceLauncher() {
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => { setOpen(false); }, [pathname]);
  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "j") { e.preventDefault(); setOpen((o) => !o); }
    };
    const onOpen = () => setOpen(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener("jb:open-ace", onOpen);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("jb:open-ace", onOpen); };
  }, []);
  if (!can("ai")) return null;
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} aria-label="Ask JB AI" aria-keyshortcuts="Control+J Meta+J" data-testid="ace-launcher"
              className="hidden items-center gap-1.5 rounded-full bg-jb/15 lg:flex px-3 py-1.5 text-xs font-semibold text-jb-soft transition hover:bg-jb/25">
        <Sparkles size={14} aria-hidden /> <span>JB AI</span>
      </button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="right" className="flex w-full flex-col border-white/[0.06] bg-panel p-4 text-white sm:max-w-md">
          <div className="mb-3 flex items-center gap-2 pr-8">
            <SheetTitle className="inline-flex items-center gap-1.5 text-base font-semibold text-white"><Sparkles size={16} className="text-jb" aria-hidden /> JB AI</SheetTitle>
            <InfoTip text={ACE_TIP} />
            <Link to="/assistant" aria-label="Open JB AI as a full page" className="ml-auto rounded-full p-1.5 text-white/50 transition hover:bg-white/10 hover:text-white"><Expand size={15} /></Link>
          </div>
          <SheetDescription className="sr-only">Ask JB AI to look things up or prepare an action</SheetDescription>
          <div className="min-h-0 flex-1"><AceChat compact onNavigate={() => setOpen(false)} /></div>
        </SheetContent>
      </Sheet>
    </>
  );
}
