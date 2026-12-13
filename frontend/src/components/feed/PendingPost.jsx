/**
 * A post or report that is still in the outbox (P20): it shows at the top of the feed at once, with its photos, the time
 * it was written and a status chip. It is laid out exactly like the delivered card (StoryCard on a laptop, PhonePost
 * on a phone: same header lines, same content column, same footer height), so when it is delivered and the feed swaps
 * in the server's record nothing moves: "Saved on this device" becomes "Sent offline, delivered ..." and the chip row
 * becomes the reactions row. A refused one shows why, with Try again and Remove.
 */
import { FileText, Globe, Lock, Monitor, Smartphone, Users } from "lucide-react";
import { Avatar, Report, TagText, WhereMap, snippet, whenShort } from "@/components/feed/StoryCard";
import { usePhone } from "@/components/feed/phone";
import { OutboxChip } from "@/components/layout/OfflineBar";
import { pendingPhotos, recall, removeItem, retryItem, useOnline } from "@/lib/offline";
import { fmtDateTime } from "@/lib/format";

const SEE = {
  everyone: [Globe, "Everyone in the company can see this"],
  team: [Users, "Visible to the team"],
  private: [Lock, "Only you and the people tagged"],
};
const VIA = { android: ["Android", Smartphone], ios: ["iOS", Smartphone], web: ["Web", Monitor] };

/** The person's role name as the feed shows it ("Sales Representative"), from the last feed kept on this device. */
function knownRole(userId) {
  if (!userId) return null;
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (!k?.startsWith(`jb_last:${userId}:feed:`)) continue;
      const hit = (recall(userId, k.slice(`jb_last:${userId}:`.length)) || []).find((p) => p.actor?.id === userId && p.actor?.role);
      if (hit) return hit.actor.role;
    }
  } catch { /* storage unavailable */ }
  return null;
}

/** What the feed needs to draw a queued post: kept in the outbox item's `local`. */
export function postLocal({ user, body, template, answers, audience, company }) {
  const fields = (template?.fields || []).map((f) => ({ key: f.key, label: f.label, value: answers?.[f.key] }))
    .filter(({ value: v }) => (Array.isArray(v) ? v.length : String(v ?? "").trim()))
    .map((f) => ({ ...f, value: Array.isArray(f.value) ? f.value : String(f.value) }));
  return {
    actor: { id: user?.id, name: user?.name, role: knownRole(user?.id), department: user?.department || null },
    body: body?.trim() || "", label: template?.label || "", fields,
    visibility: audience, customer_code: company ? company.slug.replace(/^company:/, "") : null, company: company?.label || null,
  };
}

/** The outbox label for a post: "Post: <first words>", or the report or photo when there is no text. */
export function postLabel({ body, template, photos }) {
  const text = snippet(body);
  if (text) return `Post: ${text}`;
  if (template?.label) return `Report: ${template.label}`;
  return photos?.length ? `Post: ${photos.length === 1 ? "a photo" : `${photos.length} photos`}` : "Post";
}

/** A field from the queued form (lat, lng, via...). */
const formValue = (item, key) => (item.body?.kind === "form" ? item.body.entries.find(([k]) => k === key)?.[1] : item.body?.data?.[key]);

/** The queued item drawn as the `post` the delivered card will get, so both cards read the same values. */
function asPost(item) {
  const l = item.local || {};
  const lat = formValue(item, "lat"), lng = formValue(item, "lng");
  // older items kept fields as [label, value] pairs
  const fields = (l.fields || []).map((f, i) => (Array.isArray(f) ? { key: `${i}`, label: f[0], value: f[1] } : f));
  return {
    actor: l.actor || {}, body: l.body, visibility: l.visibility, at: item.captured_at,
    report: l.label ? { label: l.label, fields } : null, via: formValue(item, "via") || "web",
    geo: lat != null && lat !== "" ? { lat: Number(lat), lng: Number(lng), accuracy_m: Number(formValue(item, "accuracy_m")) || null } : null,
  };
}

/** Photos like the delivered card: the first one large, any others as file rows. */
function Photos({ item }) {
  const urls = pendingPhotos(item);
  if (!urls.length) return null;
  const names = (item.body?.entries || []).filter(([k, v]) => k === "photos" && v instanceof Blob).map(([, , n]) => n || "Photo");
  return (
    <div className="mt-3 grid gap-2">
      <div className="overflow-hidden rounded-xl bg-inset"><img src={urls[0]} alt="Waiting to send" className="aspect-[4/3] w-full object-cover" /></div>
      {names.slice(1).map((n, i) => (
        <span key={urls[i + 1]} className="flex items-center gap-2 rounded-xl bg-white/[0.04] px-3 py-2 text-[14px] text-white/85">
          <FileText size={15} className="shrink-0 text-white/55" /> <span className="truncate">{n}</span>
        </span>
      ))}
    </div>
  );
}

/** Chip, and for a refused post Try again and Remove; sits where the reactions will be. */
function Actions({ item, online }) {
  return (
    <>
      <span className="inline-flex min-h-11 items-center px-2"><OutboxChip item={item} /></span>
      {item.status === "failed" && (
        <span className="ml-auto flex gap-2">
          <button type="button" disabled={!online} onClick={() => retryItem(item.id)}
            className="h-11 rounded-full bg-jb px-5 text-[14px] font-semibold text-black active:scale-[0.97] disabled:opacity-40">Try again</button>
          <button type="button" onClick={() => removeItem(item.id)}
            className="h-11 rounded-full bg-white/[0.08] px-5 text-[14px] font-semibold text-white active:scale-[0.97]">Remove</button>
        </span>
      )}
    </>
  );
}

// one short line, in the place the delivered card says "Sent offline, delivered 2:15 AM"
const NOTE = "Saved on this device, not sent yet";

export default function PendingPost({ item }) {
  const online = useOnline();
  const phone = usePhone();
  const post = asPost(item);
  const failed = item.status === "failed";
  const [SeeIcon, seeLabel] = SEE[post.visibility] || SEE.everyone;
  const position = post.actor.role || post.actor.department;
  const company = item.local?.company;
  const reason = failed && item.reason && <p role="alert" className="text-[14px] text-red-300">{item.reason}</p>;
  const content = (
    <>
      {post.report?.label && <p className="-mb-1 text-[13px] text-white/55">{post.report.label}</p>}
      {post.body && <p className={`whitespace-pre-line leading-relaxed text-white ${phone ? "text-[16px]" : "text-[15px]"}`}><TagText text={post.body} /></p>}
      {company && <p className={`flex flex-wrap gap-x-3 ${phone ? "text-[15px] font-medium" : "text-[14px]"}`}><span className="text-jb-soft">{company}</span></p>}
      <Report report={post.report} />
      <Photos item={item} />
      <WhereMap post={post} className="" />
      {reason}
    </>
  );

  if (phone) {
    const [viaName, ViaIcon] = VIA[post.via] || VIA.web;
    return (
      <article data-testid="pending-post" className="-mx-4 bg-ink-800 px-4 pb-2 pt-4 sm:-mx-6 sm:px-6">
        <header className="flex items-start gap-3">
          <Avatar name={post.actor.name} userId={post.actor.id} size={44} />
          <div className="min-w-0 flex-1">
            <p className="text-[16px] leading-snug text-white"><span className="font-semibold text-jb-soft">{post.actor.name}</span> <span>wrote a story</span></p>
            <p className="mt-0.5 flex min-w-0 items-center gap-1.5 text-[13px] text-white/60">
              {position && <><span className="min-w-0 truncate">{position}</span><span aria-hidden>·</span></>}
              <time dateTime={post.at} title={fmtDateTime(post.at)} className="shrink-0">{whenShort(post.at)}</time>
              <span aria-hidden>·</span>
              <span title={seeLabel} className="inline-flex shrink-0"><SeeIcon size={13} aria-label={seeLabel} /></span>
            </p>
            <p className="mt-0.5 text-[12.5px] text-white/45">{NOTE}</p>
          </div>
          {/* the delivered card's menu button sits here (44 px on touch screens) */}
          <span className="-my-1 h-8 w-8 shrink-0 [@media(pointer:coarse)]:w-11" aria-hidden />
        </header>
        <div className="mt-3 grid gap-3">{content}</div>
        <p className="mt-2.5 flex flex-wrap items-center gap-x-2 text-[12.5px] text-white/50">
          {post.geo && <><span>Location added</span><span aria-hidden>·</span></>}
          <span className="inline-flex items-center gap-1"><ViaIcon size={12} aria-hidden /> {viaName}</span>
        </p>
        <footer className="-mx-2 mt-1 flex flex-wrap items-center"><Actions item={item} online={online} /></footer>
      </article>
    );
  }

  return (
    <article data-testid="pending-post" className="rounded-[20px] bg-ink-800 p-5">
      <header className="flex items-start gap-3">
        <Avatar name={post.actor.name} userId={post.actor.id} />
        <div className="min-w-0 flex-1">
          <p className="text-[16px] leading-snug text-white"><span className="font-semibold text-jb-soft">{post.actor.name}</span> <span>wrote a story</span></p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-[13px] text-white/55">
            {position && <span>{position}</span>}
            {position && <span aria-hidden>·</span>}
            <time dateTime={post.at} title={fmtDateTime(post.at)}>{whenShort(post.at)}</time>
            <span aria-hidden>·</span>
            <span title={seeLabel} className="inline-flex items-center"><SeeIcon size={13} aria-label={seeLabel} /></span>
          </p>
          <p className="mt-0.5 text-[12.5px] text-white/45">{NOTE}</p>
        </div>
      </header>
      <div className="mt-3 grid gap-3 sm:pl-[52px]">{content}</div>
      <footer className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[14px] sm:pl-[40px]"><Actions item={item} online={online} /></footer>
    </article>
  );
}
