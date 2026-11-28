import { useCallback, useEffect, useRef, useState } from "react";
import { Bell } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { Badge } from "@/components/ui";

const TIER_TONE = { admin: "blue", urgent: "red", standard: "neutral" };

export default function NotificationBell() {
  const [open, setOpen] = useState(false);
  const [count, setCount] = useState(0);
  const [items, setItems] = useState([]);
  const ref = useRef(null);
  const nav = useNavigate();

  const refresh = useCallback(async () => {
    try {
      setCount((await api.get("/notifications/unread-count")).data.total);
    } catch { /* offline: keep last count */ }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 30000);
    return () => clearInterval(t);
  }, [refresh]);

  useEffect(() => {
    if (!open) return;
    api.get("/notifications", { params: { limit: 8 } }).then((r) => setItems(r.data.items)).catch(() => {});
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const esc = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, [open]);

  const openItem = async (n) => {
    if (!n.read) await api.post(`/notifications/${n.id}/read`).catch(() => {});
    setOpen(false);
    refresh();
    if (n.link) nav(n.link);
  };

  return (
    <div className="relative" ref={ref}>
      <button aria-label={`Notifications${count ? `, ${count} unread` : ""}`} aria-expanded={open} onClick={() => setOpen((o) => !o)}
              className="relative rounded-full p-2 text-white/70 transition hover:bg-white/10 active:scale-95">
        <Bell size={18} />
        {count > 0 && (
          <span className="absolute -right-0.5 -top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-jb px-1 text-[10px] font-bold text-black">
            {count > 99 ? "99+" : count}
          </span>
        )}
      </button>
      {open && (
        <div className="card absolute right-0 z-30 mt-2 w-[min(22rem,calc(100vw-2rem))] origin-top-right animate-in fade-in zoom-in-95 duration-150">
          <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-3">
            <p className="text-sm font-semibold">Notifications</p>
            <button className="text-xs text-white/50 hover:text-white"
                    onClick={async () => { await api.post("/notifications/read-all"); setItems((i) => i.map((n) => ({ ...n, read: true }))); refresh(); }}>
              Mark all read
            </button>
          </div>
          <ul className="max-h-96 overflow-y-auto">
            {items.length === 0 && <li className="px-4 py-8 text-center text-sm text-white/40">You're all caught up.</li>}
            {items.map((n) => (
              <li key={n.id}>
                <button onClick={() => openItem(n)} className={`block w-full px-4 py-3 text-left transition hover:bg-white/[0.04] ${n.read ? "opacity-60" : ""}`}>
                  <div className="flex items-center gap-2">
                    <Badge tone={TIER_TONE[n.tier]}>{n.tier}</Badge>
                    <span className="ml-auto text-[11px] text-white/40">{timeAgo(n.created_at)}</span>
                  </div>
                  <p className="mt-1 text-sm font-medium">{n.title}</p>
                  {n.body && <p className="mt-0.5 line-clamp-2 text-xs text-white/50">{n.body}</p>}
                </button>
              </li>
            ))}
          </ul>
          <Link to="/notifications" onClick={() => setOpen(false)} className="block border-t border-white/[0.06] px-4 py-2.5 text-center text-xs font-semibold text-jb-soft hover:text-jb">
            See all
          </Link>
        </div>
      )}
    </div>
  );
}
