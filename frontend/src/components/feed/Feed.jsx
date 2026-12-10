/** The activity feed (P11): newest first, "Show older" pages back. `params` filters it (customer, tag, actor, kind).
 * P18A: when someone else posts, a "N new posts" pill appears instead of the list jumping; a tap reveals them. */
import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from "react";
import { ArrowUp } from "lucide-react";
import { api, errorText } from "@/lib/api";
import StoryCard from "@/components/feed/StoryCard";
import PhonePost from "@/components/feed/PhonePost";
import { usePhone } from "@/components/feed/phone";
import { PresenceCtx, usePresence } from "@/lib/presence";
import { useAuth } from "@/lib/auth";
import { useLive } from "@/lib/live";
import { haptic } from "@/lib/haptics";
import { reducedMotion } from "@/lib/effects";
import PendingPost from "@/components/feed/PendingPost";
import { isNetworkError, recall, remember, usePending, useSentRefresh } from "@/lib/offline";
import useArrivals from "@/components/ui/motion/useArrivals";
import { SkeletonRows } from "@/components/ui/Skeleton";

const Feed = forwardRef(function Feed({ params, empty = "Nothing posted yet." }, ref) {
  const key = JSON.stringify(params || {});
  const { user } = useAuth();
  const phone = usePhone();
  const Card = phone ? PhonePost : StoryCard;
  const [items, setItems] = useState([]);
  const [next, setNext] = useState(null);
  const [state, setState] = useState({ loading: true, error: null });
  const [fresh, setFresh] = useState([]);   // posts by others that arrived while this list was open
  const have = useRef(items);
  have.current = items;

  const load = useCallback(async (before) => {
    setState({ loading: true, error: null });
    try {
      const r = await api.get("/activity/feed", { params: { ...JSON.parse(key), before: before || undefined, limit: 20 } });
      if (!before && user?.id) remember(user.id, `feed:${key}`, r.data.items);
      setItems((xs) => (before ? [...xs, ...r.data.items] : r.data.items));
      if (!before) setFresh([]);
      setNext(r.data.next);
      setState({ loading: false, error: null });
    } catch (e) {
      const last = !before && user?.id ? recall(user.id, `feed:${key}`) : null;
      if (last && isNetworkError(e)) { setItems(last); setState({ loading: false, error: null }); return; }
      setState({ loading: false, error: errorText(e) });
    }
  }, [key, user?.id]);

  useEffect(() => { load(); }, [load]);
  useImperativeHandle(ref, () => ({ prepend: (p) => setItems((xs) => [p, ...xs.filter((x) => x.id !== p.id)]), reload: () => load() }), [load]);

  // Ask the server what is new for this filter (so the count is right and respects who may see what), once per burst.
  const timer = useRef(null);
  const peek = useCallback(() => {
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      try {
        const r = await api.get("/activity/feed", { params: { ...JSON.parse(key), limit: 20 } });
        const newest = have.current[0] ? new Date(have.current[0].at).getTime() : 0;
        const known = new Set(have.current.map((x) => x.id));
        setFresh(r.data.items.filter((p) => !known.has(p.id) && p.actor?.id !== user?.id && new Date(p.at).getTime() >= newest));
      } catch { /* the pill is a courtesy */ }
    }, 500);
  }, [key, user?.id]);
  useEffect(() => () => clearTimeout(timer.current), []);
  useLive("post", (e) => { if (e.actor_id !== user?.id) peek(); });
  useLive("resync", peek);

  // P20: posts made offline show at the top at once; when one is delivered the server's record takes its place
  const queued = usePending("post");
  const filtered = !!(params && (params.tag || params.actor || params.kind || params.q || params.date_from || params.date_to));
  const pendingPosts = filtered ? [] : [...queued].reverse().filter((it) => !params?.customer || it.local?.customer_code === params.customer);
  const delivered = useCallback((e) => { if (e.data?.id) setItems((xs) => [e.data, ...xs.filter((x) => x.id !== e.data.id)]); else load(); }, [load]);
  useSentRefresh("post", delivered);

  const reveal = () => {
    haptic("light");
    setItems((xs) => [...fresh, ...xs.filter((x) => !fresh.some((f) => f.id === x.id))]);
    setFresh([]);
    window.scrollTo({ top: 0, behavior: reducedMotion() ? "auto" : "smooth" });
  };

  const presence = usePresence(items.map((p) => p.actor?.id));
  const arrived = useArrivals(items.map((p) => p.id));  // new posts at the top slide in (Animated List)
  return (
    <PresenceCtx.Provider value={presence}>
    <section aria-label="Activity feed" className="grid gap-2 lg:gap-4">
      {fresh.length > 0 && (
        <div className="pointer-events-none sticky top-[calc(env(safe-area-inset-top)+4.25rem)] z-20 -mb-1 flex justify-center lg:top-4">
          <button type="button" onClick={reveal} data-testid="new-posts-pill"
                  className="pill-in pointer-events-auto inline-flex min-h-11 items-center gap-1.5 rounded-full bg-jb px-4 text-[14px] font-semibold text-black shadow-[0_6px_20px_rgba(0,0,0,0.28)] transition-transform active:scale-95">
            <ArrowUp size={15} strokeWidth={2.5} aria-hidden /> {fresh.length} new {fresh.length === 1 ? "post" : "posts"}
          </button>
        </div>
      )}
      {pendingPosts.map((it) => <PendingPost key={it.id} item={it} />)}
      {items.map((p) => (arrived.has(p.id) ? <div key={p.id} className="jb-arrive min-w-0"><Card post={p} /></div> : <Card key={p.id} post={p} />))}
      {state.error && <p role="alert" className="text-[14px] text-red-300">{state.error}</p>}
      {!state.loading && !state.error && !items.length && !pendingPosts.length && <p className="py-10 text-center text-[15px] text-white/55">{empty}</p>}
      {state.loading && !items.length && <SkeletonRows rows={3} label="Loading feed" className="rounded-[20px] bg-ink-800" />}
      {next && !state.loading && (
        <button type="button" onClick={() => load(next)}
                className="mx-auto rounded-full px-5 py-2 text-[14px] font-semibold text-white/75 hover:bg-white/[0.06] hover:text-white">
          Show older
        </button>
      )}
    </section>
    </PresenceCtx.Provider>
  );
});

export default Feed;
