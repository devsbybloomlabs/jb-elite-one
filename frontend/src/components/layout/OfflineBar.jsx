/**
 * The offline banner and the outbox (P11.1, P20). The banner shows a tappable count ("2 waiting to send") that opens a
 * sheet listing everything the person did offline: what, when it was done, its status, and Retry / Remove for the ones
 * the server did not accept. Waiting items send themselves, in the order they were done, when the connection is back.
 */
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { ChevronRight } from "lucide-react";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { flush, removeItem, retryItem, setOutboxUser, useOnline, useOutbox } from "@/lib/offline";
import { useAuth } from "@/lib/auth";
import { fmtDateTime } from "@/lib/format";

const refused = (it, why) => toast.error(`${it.label} needs a look: ${why}`);
const bad = (it) => it.status === "failed" || it.status === "conflict";

/** Plain words for where an item stands. */
const statusOf = (it, online) => {
  if (it.status === "conflict") return { text: "Needs a look", tone: "text-amber-300" };
  if (it.status === "failed") return { text: "Not accepted", tone: "text-red-300" };
  if (it.status === "sending" || (online && it.status === "waiting")) return { text: "Sending...", tone: "text-jb-soft" };
  return { text: "Waiting to send", tone: "text-white/60" };
};

export function OutboxSheet({ open, onOpenChange }) {
  const items = useOutbox();
  const online = useOnline();
  return (
    <AdaptiveSheet open={open} onOpenChange={onOpenChange} title="Waiting to send"
      description="Saved on this device with the time you did them. They send in that order when you are online.">
      {!items.length && <p className="py-6 text-center text-[14px] text-white/60">Nothing is waiting. Everything has been sent.</p>}
      <ul className="grid gap-2 pb-2" data-testid="outbox-list">
        {items.map((it) => {
          const st = statusOf(it, online);
          return (
            <li key={it.id} className="rounded-2xl bg-ink-700 px-3.5 py-3 light:border light:border-black/10">
              <div className="flex items-start gap-2">
                <p className="min-w-0 flex-1 truncate text-[15px] font-semibold text-white">{it.label}</p>
                <span className={`shrink-0 text-[12.5px] font-semibold ${st.tone}`}>{st.text}</span>
              </div>
              <p className="text-[12.5px] text-white/55">Done {fmtDateTime(it.captured_at || it.created)}</p>
              {it.reason && <p className="mt-1 text-[13.5px] leading-snug text-white/80">{it.reason}</p>}
              {bad(it) && (
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <button type="button" onClick={() => retryItem(it.id, refused)} disabled={!online}
                    className="h-11 rounded-xl bg-jb text-[14px] font-semibold text-black active:scale-[0.97] disabled:opacity-40">Retry</button>
                  <button type="button" onClick={() => removeItem(it.id)}
                    className="h-11 rounded-xl bg-white/[0.08] text-[14px] font-semibold text-white active:scale-[0.97]">Remove</button>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </AdaptiveSheet>
  );
}

export default function OfflineBar() {
  const online = useOnline();
  const items = useOutbox();
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  useEffect(() => { setOutboxUser(user?.id); }, [user?.id]);
  useEffect(() => {
    if (!online || !user?.id) return undefined;
    const send = () => flush(refused);
    send();
    const t = setInterval(send, 30000);
    return () => clearInterval(t);
  }, [online, user?.id]);
  if (online && !items.length) return null;
  const waiting = items.filter((i) => !bad(i)).length, attention = items.length - waiting;
  const count = [waiting && `${waiting} waiting to send`, attention && `${attention} need${attention === 1 ? "s" : ""} a look`].filter(Boolean).join(", ");
  return (
    <>
      <div role="status" aria-live="polite"
           className={`mb-4 flex items-center gap-2 rounded-xl px-4 py-2.5 text-[14px] ${online ? "bg-jb/10 text-white" : "bg-amber-400/15 text-amber-200"}`}>
        <span className="min-w-0 flex-1">
          {online ? (waiting ? "Sending what you saved offline..." : "Some items need a look.") : "You are offline. You can still clock in and post; they send when you are back online."}
        </span>
        {items.length > 0 && (
          <button type="button" onClick={() => setOpen(true)} data-testid="outbox-open"
                  className="flex min-h-[44px] shrink-0 items-center gap-1 rounded-lg px-2 font-semibold underline-offset-2 active:opacity-60">
            {count}<ChevronRight size={16} />
          </button>
        )}
      </div>
      <OutboxSheet open={open} onOpenChange={setOpen} />
    </>
  );
}
