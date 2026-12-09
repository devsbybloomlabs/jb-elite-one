/**
 * A post or report that is still in the outbox (P20): it shows at the top of the feed at once, with its photos, the time
 * it was written, and a "Waiting to send" chip. When it is delivered the feed swaps in the server's record. A refused
 * one shows why, with Retry and Remove.
 */
import { Avatar, TagText, whenShort } from "@/components/feed/StoryCard";
import { pendingPhotos, removeItem, retryItem, useOnline } from "@/lib/offline";

/** What the feed needs to draw a queued post: kept in the outbox item's `local`. */
export function postLocal({ user, body, template, answers, audience, company }) {
  const filled = (template?.fields || []).map((f) => [f.label, answers?.[f.key]])
    .filter(([, v]) => (Array.isArray(v) ? v.length : String(v ?? "").trim()))
    .map(([l, v]) => [l, Array.isArray(v) ? v.join(", ") : String(v)]);
  return {
    actor: { id: user?.id, name: user?.name }, body: body?.trim() || "", label: template?.label || "", fields: filled,
    visibility: audience, customer_code: company ? company.slug.replace(/^company:/, "") : null,
  };
}

export default function PendingPost({ item }) {
  const online = useOnline();
  const l = item.local || {};
  const photos = pendingPhotos(item);
  const failed = item.status === "failed";
  return (
    <article data-testid="pending-post" className="rounded-[20px] bg-ink-800 p-5 ring-1 ring-amber-300/30">
      <header className="flex items-start gap-3">
        <Avatar name={l.actor?.name} userId={l.actor?.id} />
        <div className="min-w-0 flex-1">
          <p className="text-[16px] leading-snug text-white">
            <span className="font-semibold text-jb-soft">{l.actor?.name}</span> <span>{l.label ? "filed a report" : "wrote a story"}</span>
          </p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-[13px] text-white/55">
            <time dateTime={item.captured_at}>{whenShort(item.captured_at)}</time>
            <span aria-hidden>·</span>
            <span className={`font-semibold ${failed ? "text-red-300" : "text-amber-300"}`}>
              {failed ? "Not accepted" : item.status === "sending" ? "Sending..." : "Waiting to send"}
            </span>
          </p>
        </div>
      </header>
      <div className="mt-3 grid gap-3">
        {l.label && <p className="text-[13px] text-white/55">{l.label}</p>}
        {l.body && <p className="whitespace-pre-line text-[15px] leading-relaxed text-white"><TagText text={l.body} /></p>}
        {l.fields?.length > 0 && (
          <dl className="grid gap-2">
            {l.fields.map(([k, v]) => (
              <div key={k}><dt className="text-[13px] text-white/55">{k}</dt><dd className="whitespace-pre-line text-[15px] text-white">{v}</dd></div>
            ))}
          </dl>
        )}
        {photos.length > 0 && (
          <div className="grid grid-cols-2 gap-2">
            {photos.map((u) => <img key={u} src={u} alt="Waiting to send" className="aspect-[4/3] w-full rounded-xl bg-inset object-cover" />)}
          </div>
        )}
        {failed && item.reason && <p role="alert" className="text-[14px] text-red-300">{item.reason}</p>}
        {failed ? (
          <div className="flex gap-2">
            <button type="button" disabled={!online} onClick={() => retryItem(item.id)}
              className="h-11 rounded-full bg-jb px-5 text-[14px] font-semibold text-black active:scale-[0.97] disabled:opacity-40">Retry</button>
            <button type="button" onClick={() => removeItem(item.id)}
              className="h-11 rounded-full bg-white/[0.08] px-5 text-[14px] font-semibold text-white active:scale-[0.97]">Remove</button>
          </div>
        ) : <p className="text-[13px] text-white/50">Saved on this device. It posts with this time when you are online.</p>}
      </div>
    </article>
  );
}
