/**
 * Aurora Background (after Aceternity's), sign-in page only: slow bands of JB blue drifting behind the login card.
 * Pure CSS (no WebGL, nothing to download). It moves only on a wide screen with motion allowed and a device that is not
 * asking to save data; phones, reduced motion and Save-Data get the same bands standing still, which is just a
 * gradient. CSS in index.css (.jb-aurora). Decoration only: aria-hidden.
 */
import { useEffect, useState } from "react";

export default function AuroraBackdrop() {
  const [lite, setLite] = useState(false);
  useEffect(() => { setLite(!!navigator.connection?.saveData || (navigator.hardwareConcurrency || 8) <= 2); }, []);
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 overflow-hidden">
      <div className="jb-aurora absolute -inset-[10px]" data-lite={lite || undefined} />
    </div>
  );
}
