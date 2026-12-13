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
import { Switch } from "@/components/ui/shadcn/switch";

const Option = ({ icon: Icon, title, note, checked, onChange, disabled }) => (
  <label className="flex min-h-[44px] cursor-pointer items-center gap-3.5 rounded-xl px-3 py-2 transition-colors hover:bg-white/[0.04]">
    <span aria-hidden className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-jb/15 text-jb-soft"><Icon size={18} strokeWidth={2.1} /></span>
    <span className="min-w-0 flex-1">
      <span className="block text-[15px] font-semibold">{title}</span>
      <span className="mt-0.5 block text-[13px] text-white/50">{note}</span>
    </span>
    <Switch checked={checked} onCheckedChange={onChange} disabled={disabled} aria-label={title} />
  </label>
);

export default function LinkedMicrosoft() {
  const [me, setMe] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api.get("/m365/me").then((r) => setMe(r.data)).catch(() => setMe(false)), []);

  useEffect(() => {
    load();
    const q = new URLSearchParams(window.location.search);
    if (q.get("ms_linked")) toast.success("Microsoft account linked.");
    if (q.get("ms_error")) toast.error(q.get("ms_error"));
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
    <section aria-label="Linked Microsoft account" className="mb-7" data-testid="ms-settings">
      <h2 className="mb-2 px-4 text-[13px] font-semibold text-white/50">Linked Microsoft account</h2>
      <div className="flex flex-col gap-px rounded-3xl bg-white/[0.045] p-1.5">
        <div className="flex items-center gap-3.5 px-3 py-3">
          <span aria-hidden className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-jb/15">
            <svg width="16" height="16" viewBox="0 0 21 21"><rect width="10" height="10" fill="#f25022" /><rect x="11" width="10" height="10" fill="#7fba00" /><rect y="11" width="10" height="10" fill="#00a4ef" /><rect x="11" y="11" width="10" height="10" fill="#ffb900" /></svg>
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-[15px] font-semibold">{me.linked ? "Linked" : "Not linked"}</span>
            <span className={`mt-0.5 block text-[13px] ${me.linked ? "text-emerald-300" : "text-white/50"}`}>
              {me.linked ? me.upn : "Link it once to sign in with Microsoft and use the Teams app."}
            </span>
          </span>
          {me.linked
            ? <Button variant="ghost" disabled={busy} onClick={unlink}>Unlink</Button>
            : <Button disabled={busy} onClick={start} data-testid="ms-link">Link Microsoft</Button>}
        </div>
        {me.linked && me.features?.calendar && (
          <Option icon={CalendarDays} title="Outlook calendar" checked={me.calendar_sync} onChange={(v) => set({ calendar_sync: v })}
                  note="Your itinerary and planned visits appear in your Outlook calendar and follow changes." />
        )}
        {me.linked && me.calendar_sync && (
          <div className="px-3 pb-2 text-[13px] text-white/50">
            {me.sync_error ? <span className="text-amber-300">Last sync failed: {me.sync_error}. </span> : null}
            <button type="button" onClick={syncNow} className="font-semibold text-jb-soft hover:underline">Sync now</button>
          </div>
        )}
        {me.linked && (
          <Option icon={Mail} title="Send customer replies from my mailbox" checked={me.send_as_me} onChange={(v) => set({ send_as_me: v })}
                  note="Replies you send from the Inbox come from your own address instead of the shared one." />
        )}
        {me.linked && (
          <Option icon={MessageSquare} title="Morning brief in Teams" checked={me.teams_brief} onChange={(v) => set({ teams_brief: v })}
                  note={me.teams_chat ? "Your brief arrives in your Teams chat with JB Elite One at 7:30." : "Open the JB Elite One app in Teams and type hi so it knows your chat."} />
        )}
      </div>
    </section>
  );
}
