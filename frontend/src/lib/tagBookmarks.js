/** Bookmarked ziptags (Squadzip: "bookmarking of ziptags"): a short list per person, kept on this device. */
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";

const key = (uid) => `jb_tag_bookmarks:${uid || "anon"}`;
const read = (uid) => { try { const v = JSON.parse(localStorage.getItem(key(uid)) || "[]"); return Array.isArray(v) ? v : []; } catch { return []; } };
const subs = new Set();

export function useTagBookmarks() {
  const { user } = useAuth();
  const uid = user?.id;
  const [list, setList] = useState(() => read(uid));
  useEffect(() => { setList(read(uid)); const f = () => setList(read(uid)); subs.add(f); return () => subs.delete(f); }, [uid]);
  const toggle = useCallback((tag) => {
    const cur = read(uid);
    const next = cur.some((t) => t.slug === tag.slug) ? cur.filter((t) => t.slug !== tag.slug) : [{ slug: tag.slug, label: tag.label, type: tag.type }, ...cur].slice(0, 20);
    localStorage.setItem(key(uid), JSON.stringify(next));
    subs.forEach((f) => f());
  }, [uid]);
  return { list, has: (slug) => list.some((t) => t.slug === slug), toggle };
}
