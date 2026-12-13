import { useEffect, useState } from "react";
import { Bell } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { refreshUnread, useUnread } from "@/lib/unread";
import { Badge } from "@/components/ui";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";
import AnimatedList from "@/components/ui/motion/AnimatedList";
import { useAuth } from "@/lib/auth";
import { canOpenPath } from "@/lib/access";

const TIER_TONE = { admin: "blue", urgent: "red", standard: "neutral" };

export default function NotificationBell() {
  const [open, setOpen] = useState(false);
  const count = useUnread();
  const [items, setItems] = useState([]);
  const [failed, setFailed] = useState(false);
  const nav = useNavigate();
  const { can } = useAuth();
  const refresh = refreshUnread;

  useEffect(() => {
    if (!open) return;
    api.get("/notifications", { params: { limit: 8 } }).then((r) => { setItems(r.data.items); setFailed(false); }).catch(() => setFailed(true));
  }, [open]);

  const openItem = async (n) => {
    if (!n.read) await api.post(`/notifications/${n.id}/read`).catch(() => {});
    setOpen(false);
    refresh();
    if (n.link && canOpenPath(n.link, can)) nav(n.link);
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button type="button" aria-label={`Notifications${count ? `, ${count} unread` : ""}`}
                className="relative rounded-full p-2 text-white/70 transition hover:bg-white/10 active:scale-95">
          <Bell size={18} />
          {count > 0 && (
            <span className="absolute -right-0.5 -top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-jb px-1 text-[10px] font-bold text-black">
              {count > 99 ? "99+" : count}
            </span>
          )}
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[min(22rem,calc(100vw-2rem))] rounded-2xl border-white/[0.06] bg-ink-800 p-0 text-white">
        <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-3">
          <p className="text-sm font-semibold">Notifications</p>
          <button type="button" className="text-xs text-white/50 hover:text-white"
                  onClick={() => api.post("/notifications/read-all").then(() => { setItems((i) => i.map((n) => ({ ...n, read: true }))); refresh(); },
                    (e) => toast.error(errorText(e)))}>
            Mark all read
          </button>
        </div>
        {/* P21 H2: Animated List: the latest alerts pop in, staggered, each time the menu opens */}
        {failed && items.length === 0 && <p className="px-4 py-8 text-center text-sm text-white/60" role="alert">Couldn't load your notifications. Check your connection and open this again.</p>}
        {!failed && items.length === 0 && <p className="px-4 py-8 text-center text-sm text-white/40">You're all caught up.</p>}
        {items.length > 0 && (
          <AnimatedList kind="list" aria-label="Latest notifications" maxHeight={384} items={items} getKey={(n) => n.id}
            className="gap-0"
            renderItem={(n) => (
              <button type="button" onClick={() => openItem(n)} className={`block w-full px-4 py-3 text-left transition hover:bg-white/[0.04] focus-visible:bg-white/[0.06] focus-visible:outline-none ${n.read ? "opacity-60" : ""}`}>
                <div className="flex items-center gap-2">
                  <Badge tone={TIER_TONE[n.tier]}>{n.tier}</Badge>
                  <span className="ml-auto text-[11px] text-white/40">{timeAgo(n.created_at)}</span>
                </div>
                <p className="mt-1 text-sm font-medium">{n.title}</p>
                {n.body && <p className="mt-0.5 line-clamp-2 text-xs text-white/50">{n.body}</p>}
              </button>
            )} />
        )}
        <Link to="/notifications" onClick={() => setOpen(false)} className="block border-t border-white/[0.06] px-4 py-2.5 text-center text-xs font-semibold text-jb-soft hover:text-jb">
          See all
        </Link>
      </PopoverContent>
    </Popover>
  );
}
