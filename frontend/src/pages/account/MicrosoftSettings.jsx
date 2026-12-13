/**
 * Account > Settings > Linked Microsoft account (P26D). Link or unlink the work account used for Sign in with
 * Microsoft and the Teams app, and choose what JB Elite One may do with it: put the itinerary in Outlook, send customer
 * replies from the person's own mailbox, post the morning brief to their Teams chat. Shown only when an admin switched
 * Microsoft sign-in on, or the person is already linked.
 */
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { CalendarDays, Mail, MessageSquare } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { Button } from "@/components/ui";
import { msErrorText } from "@/lib/msErrors";
import MicrosoftLogo from "@/components/ui/MicrosoftLogo";
import { useConfirm } from "@/components/biz";
import { Row, Section, Toggle } from "./kit";

export default function MicrosoftSettings() {
  const [me, setMe] = useState(null);
  const [busy, setBusy] = useState(false);
  const [confirmUi, ask] = useConfirm();
  const load = useCallback(() => api.get("/m365/me").then((r) => setMe(r.data)).catch(() => setMe(false)), []);

  useEffect(() => {
    load();
    const q = new URLSearchParams(window.location.search);
    if (q.get("ms_linked")) toast.success("Microsoft account linked.");
    if (q.get("ms_error")) toast.error(msErrorText(q.get("ms_error")));
    if (q.get("ms_linked") || q.get("ms_error")) window.history.replaceState(null, "", window.location.pathname);
  }, [load]);

  if (!me || (!me.sso && !me.linked)) return null;

  const start = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/auth/microsoft/link-start", { app: window.location.origin });
      window.location.assign(data.url);
    } catch (e) { toast.error(errorText(e)); setBusy(false); }
  };
  const unlink = async () => {
    setBusy(true);
    try { await api.delete("/m365/link"); toast.success("Microsoft account unlinked."); await load(); }
    catch (e) { toast.error(errorText(e)); } finally { setBusy(false); }
  };
  const set = async (patch) => {
    try { await api.patch("/m365/me", patch); await load(); }
    catch (e) { toast.error(errorText(e)); }
  };
  const syncNow = async () => {
    try { const { data } = await api.post("/m365/calendar/sync"); toast.success(`Calendar up to date (${(data.created || 0) + (data.updated || 0)} changed).`); await load(); }
    catch (e) { toast.error(errorText(e)); }
  };

  return (
    <div data-testid="ms-settings">
      {confirmUi}
      <Section title="Linked Microsoft account">
        <Row icon={MicrosoftLogo} title={me.linked ? "Linked" : "Not linked"} tone={me.linked ? "good" : undefined}
             value={me.linked ? me.upn : "Link it once to sign in with Microsoft and use the Teams app."}
             action={me.linked
               ? <Button variant="ghost" disabled={busy} onClick={() => ask({ title: "Unlink your Microsoft account?", text: "Calendar sync, sending as you and Teams briefs stop until you link it again. Signing in with Microsoft stops working too.", action: "Unlink", keep: "Keep it linked" }, unlink)}>Unlink</Button>
               : <Button disabled={busy} onClick={start} data-testid="ms-link">Link Microsoft</Button>} />
        {me.linked && me.features?.calendar && (
          <Toggle icon={CalendarDays} label="Outlook calendar" checked={me.calendar_sync} onChange={(v) => set({ calendar_sync: v })}
                  note="Your itinerary and planned visits appear in your Outlook calendar and follow changes." />
        )}
        {me.linked && me.calendar_sync && (
          <div className="px-3 pb-2 text-[13px] text-white/50">
            {me.sync_error ? <span className="text-amber-300">Last sync failed: {me.sync_error}. </span> : null}
            <button type="button" onClick={syncNow} className="hit-44 font-semibold text-jb-soft hover:underline">Sync now</button>
          </div>
        )}
        {me.linked && (
          <Toggle icon={Mail} label="Send customer replies from my mailbox" checked={me.send_as_me} onChange={(v) => set({ send_as_me: v })}
                  note="Replies you send from the Inbox come from your own address instead of the shared one." />
        )}
        {me.linked && (
          <Toggle icon={MessageSquare} label="Morning brief in Teams" checked={me.teams_brief} onChange={(v) => set({ teams_brief: v })}
                  note={me.teams_chat ? "Your brief arrives in your Teams chat with JB Elite One at 7:30." : "Open the JB Elite One app in Teams and type hi so it knows your chat."} />
        )}
      </Section>
    </div>
  );
}
