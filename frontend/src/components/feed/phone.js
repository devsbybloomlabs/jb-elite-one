/** True below the `lg` breakpoint (the phone layout of Home and the feed). Follows rotation and window resizes. */
import { useEffect, useState } from "react";

const QUERY = "(max-width: 1023.98px)";

export function usePhone() {
  const [phone, setPhone] = useState(() => typeof window !== "undefined" && !!window.matchMedia?.(QUERY).matches);
  useEffect(() => {
    const m = window.matchMedia?.(QUERY);
    if (!m) return undefined;
    const on = () => setPhone(m.matches);
    on();
    m.addEventListener?.("change", on);
    return () => m.removeEventListener?.("change", on);
  }, []);
  return phone;
}
