/**
 * A ziptag's own page (P11, Squadzip tag page): a header with the type icon, who made the tag and when, post and comment
 * counts and a bookmark; tabs Posts and User Dash; on a Posts tab a "What's happening?" composer that starts with the tag
 * (activity tags) and a Filter feed row. Bookmarks are saved with the account (`lib/tagBookmarks.js`), so they follow the person to any device.
 */
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Bookmark, Building2, CalendarDays, Hash, Package, User } from "lucide-react";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { useTagBookmarks } from "@/lib/tagBookmarks";
import { fmtDateTime } from "@/lib/format";
import Feed from "@/components/feed/Feed";
import Composer from "@/components/feed/Composer";
import { Avatar } from "@/components/feed/StoryCard";
import RubberSegment from "@/components/ui/motion/RubberSegment";
import { Skeleton } from "@/components/ui/Skeleton";

const TYPE = { activity: "Activity", company: "Company", person: "Person", product: "Product", event: "Event", group: "Group" };
const ICON = { activity: Hash, company: Building2, person: User, product: Package, event: CalendarDays };
const FILTERS = [{ value: "all", label: "All posts" }, { value: "people", label: "People's posts" }, { value: "system", label: "System updates" }];

export default function TagPage() {
  const { slug } = useParams();
  const { user } = useAuth();
  const { data, error } = useApi(`/activity/tags/${encodeURIComponent(slug)}`);
  const marks = useTagBookmarks();
  const [tab, setTab] = useState("posts");
  const [filter, setFilter] = useState("all");
  const title = data ? (data.type === "activity" ? `#${data.label}` : data.label) : "";
  const Icon = ICON[data?.type] || Hash;
  const marked = marks.has(slug);
  return (
    <div className="mx-auto max-w-[760px] pb-16">
      {error && (
        <div role="alert" className="mb-4 rounded-xl bg-red-500/10 px-3.5 py-3 text-[14px] text-red-300">
          <p>{/404|not found/i.test(String(error)) ? "That tag doesn't exist, or you can't see it." : error}</p>
          <Link to="/home" className="hit-44 mt-1 inline-flex items-center font-semibold underline underline-offset-2">Back to Home Base</Link>
        </div>
      )}
      <header className="flex items-start gap-4">
        <span aria-hidden className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-jb/15 text-jb-soft"><Icon size={26} /></span>
        <div className="min-w-0 flex-1">
          <h1 className="break-words text-[30px] font-bold leading-tight tracking-tight text-white sm:text-[34px]">{title || (!error && <Skeleton className="mt-2 h-8 w-48" />)}</h1>
          {data && (
            <>
              <p className="mt-1 text-[15px] text-white/60">
                {TYPE[data.type] || "Tag"} (ziptag) · {data.posts} post{data.posts === 1 ? "" : "s"} · {data.comments} comment{data.comments === 1 ? "" : "s"}
              </p>
              {data.first_by && (
                <p className="mt-0.5 text-[13.5px] text-white/55">
                  Created by {data.first_by.name}{data.first_at ? `, ${fmtDateTime(data.first_at)}` : ""}
                </p>
              )}
            </>
          )}
        </div>
        {data && (
          <button type="button" onClick={() => marks.toggle({ slug, label: data.label, type: data.type })} aria-pressed={marked}
                  aria-label={marked ? "Remove bookmark" : "Bookmark this ziptag"} data-testid="tag-bookmark"
                  className={`hit-44 grid h-11 w-11 shrink-0 place-items-center rounded-full transition active:scale-95 ${marked ? "bg-jb/15 text-jb-soft" : "text-white/55 hover:bg-white/[0.06] hover:text-white"}`}>
            <Bookmark size={20} aria-hidden fill={marked ? "currentColor" : "none"} />
          </button>
        )}
      </header>
      <TabRow as="div" plain role="tablist" aria-label="Tag views" className="mt-6">
        {[["posts", "Posts"], ["users", "User dash"]].map(([k, label]) => (
          <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)}
                  className={tabClass(tab === k)}>
            {label}
          </button>
        ))}
      </TabRow>
      <div className="mt-5 grid gap-4">
        {tab === "posts" ? (
          <>
            {data?.type === "activity" && <Composer user={user} presetTemplate={{ body: `#${data.label} `, n: slug }} />}
            <div className="-mx-1 overflow-x-auto px-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
              <RubberSegment pressed fit size="sm" aria-label="Filter feed" items={FILTERS} value={filter} onChange={setFilter} className="w-max" />
            </div>
            <Feed params={{ tag: slug, ...(filter === "all" ? {} : { group: filter }) }} empty="No posts with this tag yet." />
          </>
        ) : (
          <ol className="grid gap-1">
            {(data?.users || []).map((u) => {
              const max = data.users[0]?.posts || 1;
              return (
                <li key={u.id} className="flex items-center gap-3 rounded-xl bg-ink-800 px-4 py-3">
                  <Avatar name={u.name} size={32} userId={u.id} />
                  <span className="w-32 shrink-0 truncate text-[15px] text-white sm:w-44">{u.name}</span>
                  <span className="h-2 flex-1 rounded-full bg-white/[0.06]">
                    <span className="block h-2 rounded-full bg-jb" style={{ width: `${(100 * u.posts) / max}%` }} />
                  </span>
                  <span className="w-10 text-right text-[15px] font-semibold tabular-nums text-white">{u.posts}</span>
                </li>
              );
            })}
            {data && !data.users.length && <li className="text-[14px] text-white/60">Nobody has used this tag yet.</li>}
          </ol>
        )}
      </div>
    </div>
  );
}
