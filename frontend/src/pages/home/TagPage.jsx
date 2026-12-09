/** A ziptag's own page (P11): its posts, and who uses it (User Dash), like Squadzip's tag pages. */
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import Feed from "@/components/feed/Feed";
import { Avatar } from "@/components/feed/StoryCard";

const TYPE = { activity: "Activity", company: "Company", person: "Person", product: "Product" };

export default function TagPage() {
  const { slug } = useParams();
  const { data, error } = useApi(`/activity/tags/${encodeURIComponent(slug)}`);
  const [tab, setTab] = useState("posts");
  const title = data ? (data.type === "activity" ? `#${data.label}` : data.label) : "";
  return (
    <div className="mx-auto max-w-[760px] pb-16">
      {error && <p role="alert" className="text-red-300">{error}</p>}
      <h1 className="text-[34px] font-bold leading-tight tracking-tight text-white">{title || " "}</h1>
      {data && (
        <p className="mt-1 text-[15px] text-white/60">
          {TYPE[data.type] || "Tag"} · {data.posts} post{data.posts === 1 ? "" : "s"} · {data.comments} comment{data.comments === 1 ? "" : "s"}
          {data.first_by ? ` · first used by ${data.first_by.name}` : ""}
        </p>
      )}
      <div role="tablist" aria-label="Tag views" className="mt-6 flex gap-6">
        {[["posts", "Posts"], ["users", "User dash"]].map(([k, label]) => (
          <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)}
                  className={`relative pb-2 text-[15px] font-semibold transition ${tab === k ? "text-white" : "text-white/55 hover:text-white"}`}>
            {label}
            {tab === k && <span aria-hidden className="absolute inset-x-0 bottom-0 h-0.5 rounded-full bg-jb" />}
          </button>
        ))}
      </div>
      <div className="mt-5">
        {tab === "posts" ? <Feed params={{ tag: slug }} empty="No posts with this tag yet." /> : (
          <ol className="grid gap-1">
            {(data?.users || []).map((u) => {
              const max = data.users[0]?.posts || 1;
              return (
                <li key={u.id} className="flex items-center gap-3 rounded-xl bg-ink-800 px-4 py-3">
                  <Avatar name={u.name} size={32} userId={u.id} />
                  <span className="w-44 shrink-0 truncate text-[15px] text-white">{u.name}</span>
                  <span className="h-2 flex-1 rounded-full bg-white/[0.06]">
                    <span className="block h-2 rounded-full bg-jb" style={{ width: `${(100 * u.posts) / max}%` }} />
                  </span>
                  <span className="w-10 text-right text-[15px] font-semibold tabular-nums text-white">{u.posts}</span>
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </div>
  );
}
