import { useState } from "react";
import { useAvatarUrl } from "@/lib/avatars";

/** The initials a person shows when they have no photo: first and last name, one letter each. */
export const initialsOf = (name) => {
  const w = (name || "").split(/\s+/).filter(Boolean);
  return ((w[0]?.[0] || "J") + (w.length > 1 ? w[w.length - 1][0] : "")).toUpperCase();
};

/** A person's uploaded photo, or their initials on JB blue. Never a clock-in picture (those are proof, not a profile). */
export default function Avatar({ user, size = 36, className = "" }) {
  const initials = initialsOf(user?.name);
  const dim = { width: size, height: size, fontSize: Math.round(size * (initials.length > 1 ? 0.38 : 0.42)) };
  const shared = useAvatarUrl(user?.id);
  const [broken, setBroken] = useState(false);
  const src = user?.photo || (!broken && shared);  // my own photo straight from my profile, a colleague's from the shared map
  if (src) {
    return <img src={src} alt="" style={dim} onError={() => setBroken(true)} className={`shrink-0 rounded-full object-cover ${className}`} />;
  }
  return (
    <span aria-hidden style={dim} className={`grid shrink-0 place-items-center rounded-full bg-jb font-extrabold text-black ${className}`}>
      {initials}
    </span>
  );
}
