/** The offline banner and the queue of waiting clock-ins and posts (P11.1). Sends them when the connection is back. */
import { useEffect } from "react";
import { toast } from "sonner";
import { flush, useOnline, useOutbox } from "@/lib/offline";

export default function OfflineBar() {
  const online = useOnline();
  const items = useOutbox();
  useEffect(() => {
    if (!online) return undefined;
    const send = () => flush((it, why) => toast.error(`${it.label} was not accepted: ${why}`));
    send();
    const t = setInterval(send, 30000);
    return () => clearInterval(t);
  }, [online]);
  if (online && !items.length) return null;
  return (
    <div role="status" aria-live="polite"
         className={`mb-4 rounded-xl px-4 py-2.5 text-[14px] ${online ? "bg-jb/10 text-white" : "bg-amber-400/15 text-amber-200"}`}>
      {online
        ? `Sending ${items.length} saved item${items.length === 1 ? "" : "s"}...`
        : `You are offline. You can still clock in and post; ${items.length ? `${items.length} item${items.length === 1 ? " is" : "s are"} waiting and ` : "they "}will send when you are back online.`}
    </div>
  );
}
