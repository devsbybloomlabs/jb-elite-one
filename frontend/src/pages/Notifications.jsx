import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { fmtDateTime, timeAgo } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useLive } from "@/lib/live";
import { refreshUnread } from "@/lib/unread";
import { usePullToRefresh } from "@/lib/pullToRefresh";
import { Alert, Badge, Button, Empty, PageHeader } from "@/components/ui";
import AnimatedList from "@/components/ui/motion/AnimatedList";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { useAuth } from "@/lib/auth";
import { canOpenPath } from "@/lib/access";

const TONE = { admin: "blue", urgent: "red" };
const TIERS = [["", "All"], ["admin", "Admin"], ["urgent", "Urgent"], ["standard", "Standard"]];
const STEP = 40;

/** Alerts as a feed, newest first: an unread dot, what happened, a line of detail and when. A tap opens what it is about. */
export default function Notifications() {
  const [tier, setTier] = useState("");
  const [shown, setShown] = useState(STEP);
  const { data, loading, error, reload } = useApi("/notifications", { tier: tier || undefined, limit: 200 });
  const nav = useNavigate();
  const { can } = useAuth();
  usePullToRefresh(() => Promise.all([reload(), refreshUnread()]));
  useLive(["notification", "resync"], reload);  // a new alert slides in without a refresh (P18A)
  // SVC-20: the same alert sent twice shows once, and unread urgent ones come first (the rest stay newest first)
  const items = useMemo(() => {
    const seen = new Map();
    for (const n of data?.items || []) {
      const key = `${n.tier}|${n.title}|${n.link || ""}`;
      const first = seen.get(key);
      if (!first) seen.set(key, n);
      else if (!n.read && first.read) seen.set(key, { ...first, read: false, id: n.id });  // keep it unread, and markable
    }
    const rank = (n) => (!n.read && n.tier === "urgent" ? 0 : 1);
    return [...seen.values()].sort((a, b) => rank(a) - rank(b));
  }, [data]);
  const unread = items.filter((n) => !n.read).length;
  const open = async (n) => {
    if (!n.read) await api.post(`/notifications/${n.id}/read`).catch(() => {});
    if (n.link && canOpenPath(n.link, can)) nav(n.link); else reload();
  };
  const readAll = () => api.post("/notifications/read-all").then(() => { toast.success("All caught up"); reload(); }, (e) => toast.error(errorText(e)));
  return (
    <>
      <PageHeader title="Notifications" sub="Admin, urgent and standard alerts sent to you."
        actions={<Button variant="ghost" onClick={readAll} disabled={!unread}>Mark all read</Button>} />
      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Show">
        {TIERS.map(([t, label]) => (
          <Button key={t || "all"} variant={tier === t ? "primary" : "ghost"} aria-pressed={tier === t} onClick={() => { setTier(t); setShown(STEP); }}>{label}</Button>
        ))}
      </div>
      <Alert>{error}</Alert>
      {loading && !data && <div className="card"><SkeletonRows rows={6} /></div>}
      {data && !items.length && <Empty>{tier ? "Nothing in this group." : "You are all caught up. New alerts show up here and in the bell."}</Empty>}
      {items.length > 0 && (
        // P21 H2: Animated List: the rows pop in, staggered, when the page opens, and an alert that comes in live pops
        // in at the top (this replaces useArrivals here)
        <AnimatedList kind="list" aria-label="Notifications" maxHeight="none" items={items.slice(0, shown)} getKey={(n) => n.id}
          className="card gap-0 divide-y divide-white/[0.06]"
          renderItem={(n) => (
              <button type="button" onClick={() => open(n)}
                className="flex w-full items-start gap-3 px-4 py-3.5 text-left transition hover:bg-white/[0.03] focus-visible:bg-white/[0.05] focus-visible:outline-none active:bg-white/[0.05]">
                <span aria-hidden className={`mt-2 h-2 w-2 shrink-0 rounded-full ${n.read ? "bg-transparent" : "bg-jb"}`} />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <span className={`text-[15px] ${n.read ? "text-white/65" : "font-semibold text-white"}`}>{n.title}</span>
                    {TONE[n.tier] && <Badge tone={TONE[n.tier]}>{n.tier}</Badge>}
                    {!n.read && <span className="sr-only">Unread</span>}
                  </span>
                  {n.body && <span className="mt-0.5 line-clamp-2 block text-sm text-white/55">{n.body}</span>}
                </span>
                <time dateTime={n.created_at} title={fmtDateTime(n.created_at)} className="shrink-0 pt-0.5 text-xs text-white/45">{timeAgo(n.created_at)}</time>
              </button>
          )} />
      )}
      {items.length > shown && <div className="mt-3 text-center"><Button variant="ghost" onClick={() => setShown((s) => s + STEP)}>Show {Math.min(STEP, items.length - shown)} more</Button></div>}
    </>
  );
}
