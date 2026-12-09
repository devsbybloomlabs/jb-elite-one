import { useState } from "react";
import { useAvatarUrl } from "@/lib/avatars";

/** A person's photo, or their first initial on JB blue when they have not added one (Account and security). */
export default function Avatar({ user, size = 36, className = "" }) {
  const dim = { width: size, height: size, fontSize: Math.round(size * 0.42) };
  const shared = useAvatarUrl(user?.id);
  const [broken, setBroken] = useState(false);
  const src = user?.photo || (!broken && shared);  // my own photo straight from my profile, a colleague's from the shared map
  if (src) {
    return <img src={src} alt="" style={dim} onError={() => setBroken(true)} className={`shrink-0 rounded-full object-cover ${className}`} />;
  }
  return (
    <span aria-hidden style={dim} className={`grid shrink-0 place-items-center rounded-full bg-jb font-extrabold text-black ${className}`}>
      {(user?.name?.trim()?.[0] ?? "J").toUpperCase()}
    </span>
  );
}
