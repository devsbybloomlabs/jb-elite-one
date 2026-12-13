/**
 * One post in the activity feed (P11, Squadzip reference): who, what, where (with GPS accuracy), the report fields,
 * one large photo, ziptags and comments. Surfaces are a tone step on the page; no outlines, no resting shadows.
 */
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCheck, FileText, Globe, Lock, MessageCircle, PartyPopper, ThumbsUp, Users } from "lucide-react";
import { api, activityFileUrl, errorText } from "@/lib/api";
import { fmtDateTime, timeAgo, fmtDayShort, fmtTime } from "@/lib/format";
import PlaceButton, { PlacePreview } from "@/components/PlaceButton";
import { STATE_LABEL, usePresenceOf } from "@/lib/presence";
import { useAuth } from "@/lib/auth";
import { isNetworkError, offlineNote, removeItem, retryItem, sendOrQueue, usePending, useSentRefresh } from "@/lib/offline";
import { useLive } from "@/lib/live";
import { hashAt, useTagSearch } from "@/components/feed/hashTags";
import { useAvatarUrl } from "@/lib/avatars";
import { OutboxChip } from "@/components/layout/OfflineBar";
import { refText } from "./refLabel";
import { initialsOf } from "@/components/layout/Avatar";


const DOT = { online: "bg-emerald-400", clocked_in: "bg-jb", away: "bg-amber-300" };

/** Initials avatar; with `userId` it shows a presence dot (green online, blue clocked in, amber away). */
export function Avatar({ name, size = 40, userId }) {
  const initials = initialsOf(name);  // first and last name, the same letters as the top bar and Me sheet
  const p = usePresenceOf(userId);
  const dot = p && DOT[p.state];
  const photo = useAvatarUrl(userId);
  const [broken, setBroken] = useState(false);
  return (
    <span className="relative shrink-0" title={p ? STATE_LABEL[p.state] : undefined}>
      {photo && !broken
        ? <img src={photo} alt="" onError={() => setBroken(true)} style={{ width: size, height: size }} className="rounded-full object-cover" />
        : <span aria-hidden style={{ width: size, height: size, fontSize: size * 0.36 }}
                className="grid place-items-center rounded-full bg-white/[0.08] font-bold text-white/85">
            {initials}
          </span>}
      {dot && <span className={`absolute bottom-0 right-0 h-3 w-3 rounded-full ring-2 ring-ink-800 ${dot}`} aria-label={STATE_LABEL[p.state]} role="img" />}
    </span>
  );
}

/** The first ~`n` characters of a text on one line, cut at a word, for outbox labels ("Comment: Thanks, see you at..."). */
export function snippet(text, n = 40) {
  const t = String(text || "").replace(/\s+/g, " ").trim();
  if (t.length <= n) return t;
  const cut = t.slice(0, n);
  return `${(cut.lastIndexOf(" ") > n * 0.6 ? cut.slice(0, cut.lastIndexOf(" ")) : cut).replace(/[\s.,;:!?-]+$/, "")}...`;
}

/** Squadzip's "Tagged: Ana and 4 others": people tags as one line, the rest open on a tap. */
export function Tagged({ people, className = "" }) {
  const [more, setMore] = useState(false);
  if (!people.length) return null;
  const head = more ? people : people.slice(0, 1);
  const rest = people.length - head.length;
  return (
    <span className={className}>
      <span className="text-white/55">Tagged: </span>
      {head.map((t, i) => (
        <span key={t.slug}>{i > 0 && ", "}<Link to={tagHref(t.slug)} className="text-jb-soft hover:underline">{t.label}</Link></span>
      ))}
      {rest > 0 && <>{" and "}<button type="button" onClick={() => setMore(true)} aria-label={`Show ${rest} more tagged`} className="font-semibold text-jb-soft hover:underline">{rest} other{rest === 1 ? "" : "s"}</button></>}
    </span>
  );
}

export const tagHref = (slug) => `/tags/${encodeURIComponent(slug)}`;
/** SALES-27: a tag the system or a report template put on a post (`auto` from the API) reads as words ("#lost_order"
 *  shows "#Lost order"). Tags a person typed keep the writer's spelling. */
export const tagWords = (label) => { const t = String(label || "").replace(/_/g, " ").trim(); return t ? t[0].toUpperCase() + t.slice(1) : ""; };

/** Text with #ziptags turned into links to their tag page. */
export function TagText({ text }) {
  if (!text) return null;
  const parts = text.split(/(#[A-Za-z][A-Za-z0-9_]{1,40})/g);
  return parts.map((p, i) => (p.startsWith("#") && i % 2 === 1
    ? <Link key={i} to={tagHref(`activity:${p.slice(1).toLowerCase()}`)} className="font-medium text-jb-soft hover:underline">{p}</Link>
    : <span key={i}>{p}</span>));
}

const VERB = {
  story: "wrote a story", visit_checkin: "checked in", visit_report: "filed a visit report", clock: "", task: "completed a task",
  opp_stage: "moved a deal", expense: "filed an expense", ticket: "logged a ticket", after_work: "filed an after-work report",
  task_assigned: "assigned a task",
};

export function Where({ post, className = "mt-1" }) {
  const geo = post.geo;
  if (!geo) return null;
  const photo = (post.attachments || []).find((f) => (f.content_type || "").startsWith("image/"));
  return (
    <PlaceButton geo={geo} who={post.actor?.name} when={fmtDateTime(post.at)} photoUrl={photo ? activityFileUrl(post.id, photo.id) : null}
      title={post.kind === "clock" ? "Where this clock-in happened" : "Where this was posted"} className={className} />
  );
}

/** The small map under a post that carries a location (P17B). */
export function WhereMap({ post, className = "mt-3" }) {
  const geo = post.geo;
  if (!geo || geo.lat == null) return null;
  const photo = (post.attachments || []).find((f) => (f.content_type || "").startsWith("image/"));
  return <PlacePreview geo={geo} who={post.actor?.name} when={fmtDateTime(post.at)} photoUrl={photo ? activityFileUrl(post.id, photo.id) : null}
    title={post.kind === "clock" ? "Where this clock-in happened" : "Where this was posted"} className={className} />;
}

export function Report({ report }) {
  if (!report?.fields?.length) return null;
  return (
    <dl className="mt-3 grid gap-3">
      {report.fields.map((f) => (
        <div key={f.key}>
          <dt className="text-[13px] text-white/55">{f.label}</dt>
          {Array.isArray(f.value) ? (
            <dd className="mt-1 flex flex-wrap gap-1.5">
              {f.value.map((v) => <span key={v} className="rounded-full bg-white/[0.07] px-2.5 py-1 text-[13px] text-white/90">{v}</span>)}
            </dd>
          ) : <dd className="mt-0.5 whitespace-pre-line text-[15px] text-white"><TagText text={f.value} /></dd>}
        </div>
      ))}
    </dl>
  );
}

export function Attachments({ post }) {
  const files = post.attachments || [];
  if (!files.length) return null;
  const [first, ...rest] = files;
  const isImg = (f) => (f.content_type || "").startsWith("image/");
  return (
    <div className="mt-3 grid gap-2">
      {isImg(first) && (
        <a href={activityFileUrl(post.id, first.id)} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-xl bg-inset">
          <img src={activityFileUrl(post.id, first.id)} alt={first.name || "Photo"} loading="lazy" className="aspect-[4/3] w-full object-cover" />
        </a>
      )}
      {[...(isImg(first) ? [] : [first]), ...rest].map((f) => (
        <a key={f.id} href={activityFileUrl(post.id, f.id)} target="_blank" rel="noreferrer"
           className="flex items-center gap-2 rounded-xl bg-white/[0.04] px-3 py-2 text-[14px] text-white/85 hover:bg-white/[0.08]">
          <FileText size={15} className="shrink-0 text-white/55" /> <span className="truncate">{f.name}</span>
        </a>
      ))}
    </div>
  );
}

export function Comments({ post, onCount }) {
  const [items, setItems] = useState(null);
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const { user } = useAuth();
  const queued = usePending("comment").filter((it) => it.local?.post_id === post.id);
  // P20: a delivered comment replaces its waiting copy
  useSentRefresh("comment", (e) => {
    const c = e.data;
    if (e.item.local?.post_id === post.id && c?.id) setItems((xs) => [...(xs || []).filter((x) => x.id !== c.id), c]);
  });
  useEffect(() => {
    let live = true;
    api.get(`/activity/posts/${post.id}/comments`)
      .then((r) => live && setItems((xs) => {
        const fresh = r.data.items;  // keep a comment just sent if the list answered before it was saved
        return [...fresh, ...(xs || []).filter((x) => !fresh.some((f) => f.id === x.id))];
      }))
      .catch((e) => live && setError(isNetworkError(e) ? "You are offline. Earlier comments load when you are back online." : errorText(e)));
    return () => { live = false; };
  }, [post.id]);
  // Squadzip 20.1 "Quicktags in comments": type # and pick a ziptag
  const [caret, setCaret] = useState(0);
  const hashQ = hashAt(body, caret);
  const suggestions = useTagSearch(hashQ, "activity");
  const pickTag = (label) => {
    const before = body.slice(0, caret).replace(/#([A-Za-z0-9_]*)$/, `#${label} `);
    setBody(before + body.slice(caret)); setCaret(before.length);
  };
  const send = async (e, quicktag) => {
    e?.preventDefault?.();
    if (!body.trim() && !quicktag) return;
    setBusy(true);
    try {
      const r = await sendOrQueue({ label: `Comment: ${snippet(body || quicktag)}`, path: `/activity/posts/${post.id}/comments`, form: { body, quicktag }, kind: "comment",
        local: { post_id: post.id, body, quicktag, author: { id: user?.id, name: user?.name } } });
      if (r.conflict) setError(r.conflict);
      else if (r.data?.id) setItems((xs) => [...(xs || []).filter((x) => x.id !== r.data.id), r.data]);
      setBody("");
      if (!r.conflict) onCount(1);
    } catch (err) { setError(errorText(err)); } finally { setBusy(false); }
  };
  return (
    <div className="mt-3 grid gap-3 rounded-xl bg-inset p-3">
      {error && <p className="text-[13px] text-red-300">{error}</p>}
      {(items || []).map((c) => (
        <div key={c.id} className="flex gap-2.5">
          <Avatar name={c.author?.name} size={28} userId={c.author?.id} />
          <div className="min-w-0">
            <p className="text-[13px]"><span className="font-semibold text-white">{c.author?.name}</span> <span className="text-white/45">{timeAgo(c.at)}</span></p>
            {c.offline && <p className="text-[12px] text-white/40">{offlineNote(c)}</p>}
            {c.quicktag && <span className="mr-2 inline-block rounded-full bg-jb/15 px-2.5 py-0.5 text-[13px] font-semibold text-jb-soft">{c.quicktag}</span>}
            <p className="whitespace-pre-line text-[14px] text-white/90"><TagText text={c.body} /></p>
          </div>
        </div>
      ))}
      {queued.map((it) => (
        <div key={it.id} data-testid="pending-comment" className="flex gap-2.5 opacity-80">
          <Avatar name={it.local.author?.name} size={28} userId={it.local.author?.id} />
          <div className="min-w-0">
            <p className="text-[13px]"><span className="font-semibold text-white">{it.local.author?.name}</span>{" "}
              <OutboxChip item={it} className="ml-1 align-middle" /></p>
            {it.local.quicktag && <span className="mr-2 inline-block rounded-full bg-jb/15 px-2.5 py-0.5 text-[13px] font-semibold text-jb-soft">{it.local.quicktag}</span>}
            <p className="whitespace-pre-line text-[14px] text-white/90"><TagText text={it.local.body} /></p>
            {it.status === "failed" && (
              <p className="mt-1 text-[13px] text-red-300">{it.reason}{" "}
                <button type="button" onClick={() => retryItem(it.id)} className="min-h-11 font-semibold underline">Try again</button>{" "}
                <button type="button" onClick={() => removeItem(it.id)} className="min-h-11 font-semibold underline">Remove</button></p>
            )}
          </div>
        </div>
      ))}
      <div className="flex flex-wrap gap-1.5" aria-label="Quick replies">
        {QUICK.map((q) => (
          <button key={q} type="button" disabled={busy} onClick={() => send(null, q)}
                  className="rounded-full bg-white/[0.07] px-3 py-1 text-[13px] text-white/80 transition hover:bg-white/[0.12] active:scale-[0.97]">{q}</button>
        ))}
      </div>
      <form onSubmit={send} className="relative flex gap-2">
        <label className="sr-only" htmlFor={`c-${post.id}`}>Write a comment</label>
        <input id={`c-${post.id}`} value={body} onChange={(e) => { setBody(e.target.value); setCaret(e.target.selectionStart); }}
               onSelect={(e) => setCaret(e.target.selectionStart)}
               onKeyDown={(e) => { if (e.key === "Escape" && hashQ !== null) { e.preventDefault(); setCaret(-1); } }} placeholder="Write a comment, # to tag"
               className="min-w-0 flex-1 rounded-full bg-white/[0.06] px-4 py-2 text-[14px] text-white placeholder:text-white/35 focus:outline-none focus:ring-2 focus:ring-jb" />
        <button type="submit" disabled={busy || !body.trim()}
                className="rounded-full bg-jb px-4 py-2 text-[14px] font-semibold text-black transition active:scale-[0.97] disabled:opacity-40">Send</button>
        {hashQ !== null && suggestions.length > 0 && (
          <ul role="listbox" aria-label="Ziptags" className="absolute bottom-full left-0 z-20 mb-1 w-64 rounded-xl bg-ink-700 p-1 shadow-2xl" data-overlay="true"> {/* taste-skill-ignore: floating overlay */}
            {suggestions.map((t) => (
              <li key={t.slug}>
                <button type="button" role="option" aria-selected="false" onMouseDown={(e) => { e.preventDefault(); pickTag(t.label); }}
                        className="min-h-11 w-full rounded-lg px-3 py-1.5 text-left text-[14px] text-white hover:bg-white/10">#{t.label}</button>
              </li>
            ))}
          </ul>
        )}
      </form>
    </div>
  );
}

const QUICK = ["Noted", "Follow up", "Approved", "Great job", "Call me", "Needs photo"];
const REACTIONS = [{ type: "like", label: "Like", Icon: ThumbsUp }, { type: "celebrate", label: "Celebrate", Icon: PartyPopper },
  { type: "noted", label: "Noted", Icon: CheckCheck }];

/** "Reaction on Paolo Garcia's post", or on the post's first words when it has no author. */
const reactionLabel = (post) => (post.actor?.name ? `Reaction on ${post.actor.name}'s post` : `Reaction on "${snippet(post.title || post.body, 30) || "a post"}"`);

/** Like, celebrate or mark as noted (P13a). One tap toggles; the count updates from the server. */
export function Reactions({ post, large = false }) {
  const [counts, setCounts] = useState(post.reactions || {});
  const [mine, setMine] = useState(post.my_reactions || []);
  useLive("reaction", (e) => { if (e.post_id === post.id && e.reactions) setCounts(e.reactions); });  // P18A: others' reactions show at once
  useSentRefresh("reaction", (e) => { if (e.item.local?.post_id === post.id && e.data?.reactions) setCounts(e.data.reactions); });
  const toggle = async (type) => {
    const on = !mine.includes(type);
    setMine((m) => (on ? [...m, type] : m.filter((t) => t !== type)));
    setCounts((c) => ({ ...c, [type]: Math.max(0, (c[type] || 0) + (on ? 1 : -1)) }));
    try {
      // offline it stays as tapped (and sends later, in order); online the server's count and state win
      const r = (await sendOrQueue({ label: reactionLabel(post), path: `/activity/posts/${post.id}/reactions`, form: { type }, kind: "reaction", local: { post_id: post.id, type } })).data;
      if (r?.reactions) {
        setCounts(r.reactions);
        setMine((m) => (r.on ? [...new Set([...m, type])] : m.filter((t) => t !== type)));
      }
    } catch { setMine((m) => (on ? m.filter((t) => t !== type) : [...m, type])); }
  };
  return (
    <span className={`flex items-center ${large ? "gap-0.5" : "gap-1"}`}>
      {REACTIONS.map(({ type, label, Icon }) => {
        const on = mine.includes(type);
        return (
          <button key={type} type="button" onClick={() => toggle(type)} aria-pressed={on} aria-label={`${label}${counts[type] ? `, ${counts[type]}` : ""}`}
                  className={`inline-flex items-center gap-1.5 rounded-full transition active:scale-[0.95] ${large ? "min-h-11 min-w-11 justify-center px-3" : "px-2 py-1"} ${on ? "bg-jb/15 text-jb-soft" : "text-white/55 hover:bg-white/[0.06] hover:text-white"}`}>
            <Icon size={large ? 20 : 14} aria-hidden />{counts[type] ? <span className="tabular-nums">{counts[type]}</span> : null}
          </button>
        );
      })}
    </span>
  );
}

const SEE = {
  everyone: [Globe, "Everyone in the company can see this"],
  team: [Users, "Visible to the team"],
  private: [Lock, "Only you and the people tagged"],
};
const VIA_NAME = { ios: "iOS", android: "Android", web: "Web" };

/** "Today, 6:50 PM", "Dec 9, 6:50 PM", or with the year when it is not this year. */
export function whenShort(iso) {
  const d = new Date(iso), now = new Date();
  const t = fmtTime(iso);
  if (d.toDateString() === now.toDateString()) return `Today, ${t}`;
  const day = fmtDayShort(iso, d.getFullYear() !== now.getFullYear());
  return `${day}, ${t}`;
}

/** The comment count of a post, kept current when someone else comments (P18A). */
export function useLiveCount(post) {
  const { user } = useAuth();
  const [count, setCount] = useState(post.comment_count || 0);
  useLive("comment", (e) => { if (e.post_id === post.id && e.actor_id !== user?.id) setCount((c) => c + 1); });
  return [count, setCount];
}

export default function StoryCard({ post }) {
  const [open, setOpen] = useState(false);
  const [count, setCount] = useLiveCount(post);
  const taggedPeople = (post.tags || []).filter((t) => t.type === "person");
  const linked = (post.tags || []).filter((t) => t.type !== "activity" && t.type !== "person");
  const activity = (post.tags || []).filter((t) => t.type === "activity");
  // tags already written in the text are not repeated (and an empty row would leave a gap)
  const shownTags = activity.filter((t) => !(post.body || "").toLowerCase().includes(`#${t.label.toLowerCase()}`));
  const verb = VERB[post.kind] ?? "";
  const [SeeIcon, seeLabel] = SEE[post.visibility] || SEE.everyone;
  const position = post.actor?.role || post.actor?.department;
  return (
    <article data-post={post.id} className="feed-in rounded-[20px] bg-ink-800 p-5">
      <header className="flex items-start gap-3">
        <Avatar name={post.actor?.name} userId={post.actor?.id} />
        <div className="min-w-0 flex-1">
          <p className="text-[16px] leading-snug text-white">
            <span className="font-semibold text-jb-soft">{post.actor?.name}</span>
            {verb && <span> {verb}</span>}
          </p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-[13px] text-white/55">
            {position && <span>{position}</span>}
            {position && <span aria-hidden>·</span>}
            <time dateTime={post.at} title={fmtDateTime(post.at)}>{whenShort(post.at)}</time>
            <span aria-hidden>·</span>
            <span title={seeLabel} className="inline-flex items-center"><SeeIcon size={13} aria-label={seeLabel} /></span>
          </p>
        {post.offline && <p data-testid="offline-note" className="mt-0.5 text-[12.5px] text-white/45">{offlineNote(post)}</p>}
        </div>
      </header>

      <div className="mt-3 grid gap-3 sm:pl-[52px]">
        {post.title && <h3 className="text-[17px] font-semibold leading-snug text-white">{post.title}</h3>}
        {post.report?.label && post.kind === "story" && <p className="-mb-1 text-[13px] text-white/55">{post.report.label}</p>}
        {post.body && <p className="whitespace-pre-line text-[15px] leading-relaxed text-white"><TagText text={post.body} /></p>}
        {(linked.length > 0 || shownTags.length > 0 || taggedPeople.length > 0) && (
          <p className="flex flex-wrap gap-x-3 gap-y-1 text-[14px]">
            {linked.map((t) => <Link key={t.slug} to={tagHref(t.slug)} className="text-jb-soft hover:underline">{t.label}</Link>)}
            <Tagged people={taggedPeople} />
            {shownTags.map((t) => (
              <Link key={t.slug} to={tagHref(t.slug)} className="text-jb-soft hover:underline">#{t.auto ? tagWords(t.label) : t.label}</Link>
            ))}
          </p>
        )}
        <Report report={post.report} />
        <Attachments post={post} />
        <WhereMap post={post} className="" />
        {(post.geo || (post.via && post.via !== "web")) && (
          <p className="flex flex-wrap items-center gap-x-2 text-[13px] text-white/50">
            <Where post={post} className="" />
            {post.geo && post.via && post.via !== "web" && <span aria-hidden>·</span>}
            {post.via && post.via !== "web" && <span>Posted from {VIA_NAME[post.via] || post.via}</span>}
          </p>
        )}
      </div>

      <footer className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[14px] sm:pl-[40px]">
        <Reactions post={post} large />
        {(post.refs || []).filter((r) => r.link).slice(0, 2).map((r) => (
          <Link key={`${r.type}-${r.id}`} to={r.link} className="text-white/60 hover:text-white">{refText(r)}</Link>
        ))}
        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
                className="ml-auto inline-flex min-h-11 items-center gap-1.5 rounded-full px-3 font-semibold text-white/65 transition hover:bg-white/[0.06] hover:text-white active:scale-[0.97]">
          <MessageCircle size={18} aria-hidden /> {count ? `${count} comment${count === 1 ? "" : "s"}` : "Comment"}
        </button>
      </footer>
      {open && <div className="sm:pl-[52px]"><Comments post={post} onCount={(n) => setCount((c) => c + n)} /></div>}
    </article>
  );
}
