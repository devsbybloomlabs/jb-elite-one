/**
 * Bookmarked ziptags (Squadzip: "bookmarking of ziptags"): a short list per person, saved with the account
 * (`users.prefs.tag_bookmarks` through PATCH /auth/me/prefs, P27 UI3-14) so it follows them to another device. A list an
 * earlier version kept in this browser moves into the account the first time it is read.
 */
import { useCallback, useEffect } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const key = (uid) => `jb_tag_bookmarks:${uid || "anon"}`;
const readLocal = (uid) => { try { const v = JSON.parse(localStorage.getItem(key(uid)) || "[]"); return Array.isArray(v) ? v : []; } catch { return []; } };
const clean = (t) => ({ slug: t.slug, label: t.label || "", type: t.type || "" });

export function useTagBookmarks() {
  const { user, mergePrefs } = useAuth();
  const uid = user?.id;
  const saved = user?.prefs?.tag_bookmarks;
  const list = Array.isArray(saved) ? saved : [];
  const save = useCallback((next) => {
    mergePrefs({ tag_bookmarks: next });
    api.patch("/auth/me/prefs", { tag_bookmarks: next }).catch(() => {});
  }, [mergePrefs]);
  useEffect(() => {  // one-time move of this browser's old list into the account
    if (!uid || Array.isArray(saved)) return;
    const old = readLocal(uid).filter((t) => t?.slug).slice(0, 20).map(clean);
    if (old.length) save(old);
    try { localStorage.removeItem(key(uid)); } catch { /* private mode */ }
  }, [uid, saved, save]);
  const toggle = useCallback((tag) => {
    const cur = Array.isArray(saved) ? saved : [];
    save(cur.some((t) => t.slug === tag.slug) ? cur.filter((t) => t.slug !== tag.slug) : [clean(tag), ...cur].slice(0, 20));
  }, [saved, save]);
  return { list, has: (slug) => list.some((t) => t.slug === slug), toggle };
}
