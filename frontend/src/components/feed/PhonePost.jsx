/**
 * One post on the phone (Squadzip reference in the JB brand): a dense header (avatar, name in JB blue, "(Position -
 * Department)", the action in bold, who can see it, a menu), the time and date, a place link with the GPS accuracy,
 * where it was posted from, then a big title, ziptags, the day's itinerary on your own clock-in, the report and
 * photos. Reactions and quick replies keep the P13 behaviour. Posts run edge to edge, a tone step apart.
 */
import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, Copy, Globe, Lock, MapPin, MessageCircle, Monitor, Smartphone, Users } from "lucide-react";
import { toast } from "sonner";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";
import { activityFileUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime } from "@/lib/format";
import { offlineNote } from "@/lib/offline";
import { Attachments, Avatar, Tagged, Comments, Reactions, Report, TagText, WhereMap, tagHref, tagWords, useLiveCount, whenShort } from "@/components/feed/StoryCard";
import ItineraryRows, { useItinerary } from "@/components/feed/ItineraryRows";
import PlaceButton, { LocationDialog } from "@/components/PlaceButton";
import { refText } from "./refLabel";

const VERB = {
  story: "wrote a story", visit_checkin: "checked in", visit_report: "filed a visit report", task: "completed a task",
  opp_stage: "moved a deal", expense: "filed an expense", ticket: "logged a ticket", after_work: "filed an after-work report",
  task_assigned: "assigned a task",
};
const VIA = { android: ["Android", Smartphone], ios: ["iOS", Smartphone], web: ["Web", Monitor] };
const SEE = {
  everyone: [Globe, "Everyone in the company can see this"],
  team: [Users, "Visible to the team"],
  private: [Lock, "Only you and the people tagged"],
};

/** "Clocked in" becomes "Clocked-In" (the Squadzip heading). */
const bigTitle = (post) => (post.kind === "clock" ? (post.title || "").replace(/^Clocked (in|out)$/i, (_, w) => `Clocked-${w[0].toUpperCase()}${w.slice(1)}`) : post.title);

const sameDay = (iso) => new Date(iso).toDateString() === new Date().toDateString();

function Menu({ post, onMap }) {
  const [open, setOpen] = useState(false);
  const refs = (post.refs || []).filter((r) => r.link).slice(0, 3);
  const item = "flex w-full items-center rounded-xl px-3 py-2.5 text-left text-[15px] text-white active:bg-white/[0.08]";
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button type="button" aria-label="Post options" className="hit-44 -my-1 grid h-8 w-8 shrink-0 place-items-center rounded-full text-jb-soft active:bg-white/10">
          <ChevronDown size={18} strokeWidth={2.5} />
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-60 rounded-2xl border-0 bg-ink-700 p-1.5 shadow-2xl"> {/* taste-skill-ignore: floating menu */}
        {post.geo && <button type="button" className={item} onClick={() => { setOpen(false); onMap(); }}><MapPin size={16} className="mr-2.5 text-white/60" aria-hidden /> Show on map</button>}
        {refs.map((r) => <Link key={`${r.type}-${r.id}`} to={r.link} className={item}>{refText(r)}</Link>)}
        {(post.body || post.title) && (
          <button type="button" className={item} onClick={() => { navigator.clipboard?.writeText(post.body || post.title); toast.success("Copied"); setOpen(false); }}><Copy size={16} className="mr-2.5 text-white/60" aria-hidden /> Copy text</button>
        )}
      </PopoverContent>
    </Popover>
  );
}

export default function PhonePost({ post }) {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [map, setMap] = useState(false);
  const [count, setCount] = useLiveCount(post);
  const itin = useItinerary();
  const taggedPeople = (post.tags || []).filter((t) => t.type === "person");
  const linked = (post.tags || []).filter((t) => t.type !== "activity" && t.type !== "person");
  const activity = (post.tags || []).filter((t) => t.type === "activity");
  const verb = post.kind === "clock" ? (post.title || "").toLowerCase() : (VERB[post.kind] ?? "");
  const [SeeIcon, seeLabel] = SEE[post.visibility] || SEE.everyone;
  const [viaName, ViaIcon] = VIA[post.via] || VIA.web;
  const position = post.actor?.role || post.actor?.department;
  const mineToday = post.kind === "clock" && post.actor?.id === user?.id && /^clocked in/i.test(post.title || "") && sameDay(post.at);
  const photo = (post.attachments || []).find((f) => (f.content_type || "").startsWith("image/"));
  const title = bigTitle(post);
  const shownTags = activity.filter((t) => !(post.body || "").toLowerCase().includes(`#${t.label.toLowerCase()}`));
  const hasTags = linked.length > 0 || shownTags.length > 0 || taggedPeople.length > 0;
  return (
    <article data-post={post.id} className="feed-in -mx-4 bg-ink-800 px-4 pb-2 pt-4 sm:-mx-6 sm:px-6">
      {/* 1. who and what: one strong line, then one quiet line */}
      <header className="flex items-start gap-3">
        <Avatar name={post.actor?.name} userId={post.actor?.id} size={44} />
        <div className="min-w-0 flex-1">
          <p className="text-[16px] leading-snug text-white">
            <span className="font-semibold text-jb-soft">{post.actor?.name}</span>
            {verb && <span> {verb}</span>}
          </p>
          <p className="mt-0.5 flex min-w-0 items-center gap-1.5 text-[13px] text-white/60">
            {position && <><span className="min-w-0 truncate">{position}</span><span aria-hidden>·</span></>}
            <time dateTime={post.at} title={fmtDateTime(post.at)} className="shrink-0">{whenShort(post.at)}</time>
            <span aria-hidden>·</span>
            <span title={seeLabel} className="inline-flex shrink-0"><SeeIcon size={13} aria-label={seeLabel} /></span>
          </p>
        {post.offline && <p data-testid="offline-note" className="mt-0.5 text-[12.5px] text-white/45">{offlineNote(post)}</p>}
        </div>
        <Menu post={post} onMap={() => setMap(true)} />
      </header>
      {map && post.geo && <LocationDialog open onOpenChange={setMap} geo={post.geo} who={post.actor?.name} when={fmtDateTime(post.at)}
        photoUrl={photo ? activityFileUrl(post.id, photo.id) : null} title="Where this was posted" />}

      {/* 2. the content: title, tags, text, the day's list, report, photo, map */}
      <div className="mt-3 grid gap-3">
        {title && <h3 className={`font-bold leading-tight tracking-tight text-white ${title.length > 26 ? "text-[20px]" : "text-[24px]"}`}>{title}</h3>}
        {post.report?.label && post.kind === "story" && <p className="-mb-1 text-[13px] text-white/60">{post.report.label}</p>}
        {post.body && <p className="whitespace-pre-line text-[16px] leading-relaxed text-white"><TagText text={post.body} /></p>}
        {hasTags && (
          <p className="flex flex-wrap gap-x-3 gap-y-0.5 text-[15px] font-medium">
            {linked.map((t) => <Link key={t.slug} to={tagHref(t.slug)} className="text-jb-soft active:opacity-60">{t.label}</Link>)}
            <Tagged people={taggedPeople} />
            {shownTags.map((t) => <Link key={t.slug} to={tagHref(t.slug)} className="text-jb-soft active:opacity-60">#{t.auto ? tagWords(t.label) : t.label}</Link>)}
          </p>
        )}
        {mineToday && itin && itin.items.length > 0 && (
          <ItineraryRows items={itin.items} doneCount={itin.done} onDone={itin.reload} canDone={itin.canDone} />
        )}
        <Report report={post.report} />
        <Attachments post={post} />
        <WhereMap post={post} className="" />
      </div>

      {/* 3. meta, de-emphasised: where, and from which device */}
      <p className="mt-2.5 flex flex-wrap items-center gap-x-2 text-[12.5px] text-white/50">
        {post.geo && <PlaceButton variant="link" geo={post.geo} who={post.actor?.name} when={fmtDateTime(post.at)} className="!text-[12.5px] !text-white/55"
          photoUrl={photo ? activityFileUrl(post.id, photo.id) : null} title={post.kind === "clock" ? "Where this clock-in happened" : "Where this was posted"} />}
        {post.geo && <span aria-hidden>·</span>}
        <span className="inline-flex items-center gap-1"><ViaIcon size={12} aria-hidden /> {viaName}</span>
      </p>

      {/* 4. actions: reactions on the left, comments on the right, 44 px targets */}
      <footer className="-mx-2 mt-1 flex items-center">
        <Reactions post={post} large />
        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
                className="ml-auto inline-flex min-h-11 items-center gap-1.5 rounded-full px-3 text-[14px] font-semibold text-white/70 transition active:scale-[0.97] active:bg-white/10">
          <MessageCircle size={19} aria-hidden /> {count ? `${count} comment${count === 1 ? "" : "s"}` : "Comment"}
        </button>
      </footer>
      {open && <Comments post={post} onCount={(n) => setCount((c) => c + n)} />}
    </article>
  );
}
