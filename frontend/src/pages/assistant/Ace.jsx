import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { MessageSquare, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { PageHeader } from "@/components/ui";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { Card, useConfirm } from "@/components/biz";
import AceChat, { AceTitle } from "./AceChat";

/** /assistant: JB AI, the global assistant (P14E). Chat on the left, earlier chats and the review queue link beside it. */
export default function Ace() {
  const { can } = useAuth();
  const [params] = useSearchParams();
  const [sid, setSid] = useState(params.get("s")); // opened from the popup's "Open full page"
  const { data, reload } = useApi("/ai/agent/sessions");
  const sessions = data?.items || [];
  const [confirmUi, ask] = useConfirm();
  const remove = (s) => ask({ title: `Delete the chat "${s.title}"?`, text: "This cannot be undone.", action: "Delete", hold: true }, async () => {
    try {
      await api.delete(`/ai/agent/sessions/${s.id}`);
      if (s.id === sid) setSid(null);
      toast.success("Chat deleted");
      reload?.();
    } catch (e) { toast.error(errorText(e)); }
  });
  return (
    <>
      {confirmUi}
      <div className="hidden lg:block">{/* on a phone the chat starts at the top; the bottom bar already names JB AI */}
        <PageHeader title={<AceTitle />} sub="Ask in plain words. JB AI looks things up as you and prepares changes for you to confirm."
          actions={can("ai") && <Link to="/ai/reviews" className="rounded-full bg-white/5 px-3.5 py-1.5 text-xs text-white/70 transition hover:bg-white/10 hover:text-white">AI review queue</Link>} />
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_260px]">
        <Card className="min-w-0"><AceChat sessionId={sid} onSession={(id) => { setSid(id); reload?.(); }} /></Card>
        <Card title="Earlier chats" className="max-h-[60vh] overflow-y-auto lg:sticky lg:top-4 lg:max-h-[calc(100dvh-12rem)]">
          {sessions.length === 0 ? <p className="text-sm text-white/50">Your chats with JB AI appear here.</p> : (
            <ul className="space-y-1">
              {sessions.map((s) => (
                <li key={s.id} className={`group flex items-center gap-1 rounded-lg ${s.id === sid ? "bg-white/10" : "hover:bg-white/5"}`}>
                  <button type="button" onClick={() => setSid(s.id)} className="flex min-w-0 flex-1 items-center gap-2 px-2.5 py-2 text-left text-sm text-white/80">
                    <MessageSquare size={14} className="shrink-0 text-white/40" aria-hidden /><span className="truncate">{s.title}</span>
                  </button>
                  <button type="button" onClick={() => remove(s)} aria-label={`Delete chat ${s.title}`} className="hit-44 mr-1 grid h-7 w-7 shrink-0 place-items-center rounded-full text-white/35 transition hover:bg-white/10 hover:text-red-300 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:focus:opacity-100 [@media(hover:hover)]:group-hover:opacity-100">
                    <Trash2 size={13} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
