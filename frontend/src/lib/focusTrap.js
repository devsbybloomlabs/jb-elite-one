/**
 * Keeps Tab and Shift+Tab inside a full-screen layer that is not a Radix dialog (onboarding, the welcome), the way
 * `aria-modal` promises. On open it moves focus into the layer (its first control, or the layer itself) and on close it
 * gives focus back to where it was. A dialog or menu opened from inside the layer lives in a portal and traps itself;
 * while focus is there this trap stands aside.
 */
import { useEffect } from "react";

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), '
  + 'textarea:not([disabled]), [tabindex]:not([tabindex="-1"]), [contenteditable="true"]';

function focusables(root) {
  return [...root.querySelectorAll(FOCUSABLE)].filter((el) => el.getClientRects().length > 0 && !el.closest("[inert]"));
}

export function useFocusTrap(ref, active = true, { initial = "first" } = {}) {
  useEffect(() => {
    const root = ref.current;
    if (!active || !root) return undefined;
    const before = document.activeElement;
    if (!root.hasAttribute("tabindex")) root.setAttribute("tabindex", "-1");
    if (!root.contains(document.activeElement)) {
      const first = initial === "first" ? focusables(root)[0] : null;
      (first || root).focus({ preventScroll: true });
    }
    const onKey = (e) => {
      if (e.key !== "Tab") return;
      const at = document.activeElement;
      if (at && at !== document.body && at !== root && !root.contains(at)) return;  // a portal dialog of its own
      const list = focusables(root);
      if (!list.length) { e.preventDefault(); root.focus({ preventScroll: true }); return; }
      const i = list.indexOf(at);
      if (e.shiftKey && (i <= 0)) { e.preventDefault(); list[list.length - 1].focus(); }
      else if (!e.shiftKey && (i === -1 || i === list.length - 1)) { e.preventDefault(); list[0].focus(); }
    };
    document.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("keydown", onKey, true);
      if (before && before !== document.body && document.contains(before) && typeof before.focus === "function") {
        before.focus({ preventScroll: true });
      }
    };
  }, [ref, active, initial]);
}
