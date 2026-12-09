/** The activity feed (P11): newest first, "Show older" pages back. `params` filters it (customer, tag, actor, kind). */
import { forwardRef, useCallback, useEffect, useImperativeHandle, useState } from "react";
import { api, errorText } from "@/lib/api";
import StoryCard from "@/components/feed/StoryCard";
import PhonePost from "@/components/feed/PhonePost";
import { usePhone } from "@/components/feed/phone";
import { PresenceCtx, usePresence } from "@/lib/presence";
import { useAuth } from "@/lib/auth";
import { isNetworkError, recall, remember } from "@/lib/offline";

const Feed = forwardRef(function Feed({ params, empty = "Nothing posted yet." }, ref) {
  const key = JSON.stringify(params || {});
  const { user } = useAuth();
  const phone = usePhone();
  const Card = phone ? PhonePost : StoryCard;
  const [items, setItems] = useState([]);
  const [next, setNext] = useState(null);
  const [state, setState] = useState({ loading: true, error: null });

  const load = useCallback(async (before) => {
    setState({ loading: true, error: null });
    try {
      const r = await api.get("/activity/feed", { params: { ...JSON.parse(key), before: before || undefined, limit: 20 } });
      if (!before && user?.id) remember(user.id, `feed:${key}`, r.data.items);
      setItems((xs) => (before ? [...xs, ...r.data.items] : r.data.items));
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

  const presence = usePresence(items.map((p) => p.actor?.id));
  return (
    <PresenceCtx.Provider value={presence}>
    <section aria-label="Activity feed" className="grid gap-2 lg:gap-4">
      {items.map((p) => <Card key={p.id} post={p} />)}
      {state.error && <p role="alert" className="text-[14px] text-red-300">{state.error}</p>}
      {!state.loading && !state.error && !items.length && <p className="py-10 text-center text-[15px] text-white/55">{empty}</p>}
      {state.loading && <p className="py-6 text-center text-[14px] text-white/55">Loading feed</p>}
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
