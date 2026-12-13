/** A row of the ziptags this person bookmarked, above the feed on Home. Hidden when there are none. */
import { Link } from "react-router-dom";
import { Bookmark } from "lucide-react";
import { useTagBookmarks } from "@/lib/tagBookmarks";
import { tagHref } from "@/components/feed/StoryCard";

export default function BookmarkedTags({ className = "" }) {
  const { list } = useTagBookmarks();
  if (!list.length) return null;
  return (
    <nav aria-label="Bookmarked ziptags" className={`-mx-1 flex items-center gap-1 overflow-x-auto px-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden ${className}`}>
      <Bookmark size={15} aria-hidden className="mr-1 shrink-0 text-white/50" />
      {list.map((t) => (
        <Link key={t.slug} to={tagHref(t.slug)} className="shrink-0 rounded-full bg-white/[0.06] px-3 py-1.5 text-[13.5px] font-semibold text-jb-soft transition hover:bg-white/10 active:scale-[0.97]">
          {t.type === "activity" ? `#${t.label}` : t.label}
        </Link>
      ))}
    </nav>
  );
}
