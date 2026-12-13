// Today (P11 Home, Squadzip reference): tiles, clock-in with location, today's itinerary, a composer and the team feed.
// Every role lands here. Feed and summary come from /api/activity and fall back to the last cached answer offline.
import { router } from "expo-router";
import { Banner, Card, H1, H2, P, Pill, Row, Screen } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { greetingName } from "@/lib/names";
import { useApi } from "@/lib/useApi";
import { workOrdersLine } from "@/features/jobs/format";
import { useEffect } from "react";
import { AppState, Platform } from "react-native";
import { request } from "@/lib/api";
import { usePending } from "@/features/field/pending";
import { pendingPosts } from "@/features/home/offline";
import { ClockBand, Composer, Itinerary, Shortcuts, StoryCard, TileBand, WhosIn, type Clock, type Stop, type Tiles } from "@/features/home/components";
import { submitQueued } from "@/features/itinerary/plan";
import { orderItinerary, type Post } from "@/features/home/feed";

type Home = { date: string; plan?: { submitted_at?: string | null; items: number }; clock: Clock; itinerary: Stop[]; itinerary_done: number; tiles: Tiles };

export default function Today() {
  const { user, can } = useAuth();
  const home = useApi<Home>("/activity/home");
  const feed = useApi<{ items: Post[] }>("/activity/feed?limit=15");
  const jobs = useApi<{ work_orders: any[]; tickets: any[]; work_orders_total?: number }>(can("service") ? "/service/me/jobs" : null);
  const unread = useApi<{ count: number }>("/notifications/unread-count");
  const refresh = () => { void home.reload(); void feed.reload(); void jobs.reload(); void unread.reload(); };
  const queued = usePending(() => true, refresh); // work sent in the background: reload so the server copy replaces the queued one
  const mine = pendingPosts(queued, { id: user?.id ?? "me", name: user?.name });
  const planDone = !!home.data?.plan?.submitted_at || (home.data ? submitQueued(queued, home.data.date) : false);
  const stale = home.stale || feed.stale;
  useEffect(() => {  // presence heartbeat while the app is open (P11.1)
    const beat = () => { if (AppState.currentState === "active") request("/activity/presence", { json: { via: Platform.OS }, quiet401: true }).catch(() => {}); };
    beat();
    const t = setInterval(beat, 60000);
    const sub = AppState.addEventListener("change", beat);
    return () => { clearInterval(t); sub.remove(); };
  }, []);
  return (
    <Screen refreshing={home.loading || feed.loading} onRefresh={refresh}>
      <H1>{`Hello, ${greetingName(user?.name)}`}</H1>
      <P muted>Start here each day: clock in, work through today&apos;s list, and post what you did.</P>
      {stale ? <Banner tone="warn">You are offline. Showing what was last loaded; posts and clock-ins will sync.</Banner> : null}
      {home.data ? <TileBand tiles={home.data.tiles} canSales={can("sales")} /> : null}
      {home.data ? <ClockBand clock={home.data.clock} onDone={refresh} /> : null}
      {home.data && !planDone ? (
        <Card onPress={() => router.push("/itinerary")} label="Plan your day">
          <H2>Plan your day</H2>
          <P muted>Your itinerary for today is not submitted yet. Add what you will do and submit it.</P>
        </Card>
      ) : null}
      <WhosIn />
      {home.data ? <Itinerary items={orderItinerary(home.data.itinerary)} done={home.data.itinerary_done} /> : null}
      {can("service") ? (
        <Card onPress={() => router.push("/jobs")} label="My jobs">
          <H2>My jobs</H2>
          <P muted>{jobs.data ? workOrdersLine(jobs.data) : "Loading"}</P>
        </Card>
      ) : null}
      {unread.data?.count ? (
        <Card onPress={() => router.push("/alerts")} label="Alerts">
          <Row><H2>Alerts</H2><Pill value={`${unread.data.count} unread`} /></Row>
        </Card>
      ) : null}
      <Composer name={user?.name} onPosted={() => void feed.reload()} />
      <Shortcuts canField={can("field")} canExpenses={can("expenses")} />
      {mine.map(({ post, item }) => <StoryCard key={post.id} post={post} queued={item} />)}
      {(feed.data?.items || []).map((p) => <StoryCard key={p.id} post={p} />)}
      {feed.data && !feed.data.items.length ? <P muted>Nothing posted yet. Visits, clock-ins and deal updates show up here.</P> : null}
      {feed.error && !feed.data ? <P muted>{feed.error}</P> : null}
    </Screen>
  );
}
