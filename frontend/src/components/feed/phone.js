/** True below the `lg` breakpoint (the phone layout of Home and the feed). Follows rotation and window resizes. */
import { useMedia } from "@/lib/useMedia";

export const usePhone = () => useMedia("(max-width: 1023.98px)");
