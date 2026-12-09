/**
 * Haptics and sounds (P18A). Small, optional feedback for the moments that matter: a tick when a swipe reaches its commit
 * point, a soft blip when you clock in, approve or send a post.
 *
 * - Haptics use navigator.vibrate where the browser has it (Android Chrome); iOS Safari has none, so it does nothing there.
 *   They are skipped when the person asks for reduced motion.
 * - Sounds are two or three short sine blips made with WebAudio (no audio files), quiet, and only after a tap or swipe
 *   (browsers keep audio locked until then).
 * - One switch controls both: "Sounds and haptics" on Account (users.prefs.feedback). It is kept in localStorage so it
 *   works before the profile loads, and follows the person across devices through the profile.
 */
import { api, getToken } from "@/lib/api";
import { osReducedMotion } from "@/lib/effects";

const KEY = "jb_feedback";
const PATTERNS = { tick: 8, light: 10, success: [10, 40, 16], warn: [18, 50, 18], error: [30, 40, 30, 40, 30] };

// each cue is a list of [frequency Hz, start s, length s]; volume stays low on purpose
const CUES = {
  clock: [[660, 0, 0.09], [990, 0.08, 0.14]],
  approve: [[784, 0, 0.08], [1175, 0.07, 0.16]],
  sent: [[880, 0, 0.07], [660, 0.06, 0.12]],
};
const VOLUME = 0.035;

export const feedbackOn = () => {
  try { return localStorage.getItem(KEY) !== "off"; } catch { return true; }
};

// haptics are their own pref (P21 H1: Motion and effects Off does not mute them), so only the OS setting skips them
const reducedMotion = osReducedMotion;

/** Take the saved choice after sign-in (a profile saved on another device wins over this browser's default). */
export function adoptFeedback(serverValue) {
  if (typeof serverValue !== "boolean") return;
  try { localStorage.setItem(KEY, serverValue ? "on" : "off"); } catch { /* private mode */ }
}

export function setFeedbackOn(on) {
  try { localStorage.setItem(KEY, on ? "on" : "off"); } catch { /* private mode */ }
  if (getToken()) api.patch("/auth/me/prefs", { feedback: on }).catch(() => {});
}

/** A vibration pattern: "tick", "light", "success", "warn" or "error". */
export function haptic(kind = "light") {
  if (!feedbackOn() || reducedMotion()) return;
  try { navigator.vibrate?.(PATTERNS[kind] ?? PATTERNS.light); } catch { /* not supported */ }
}

let ctx = null;
function audio() {
  if (ctx) return ctx;
  const AC = typeof window !== "undefined" && (window.AudioContext || window.webkitAudioContext);
  if (!AC) return null;
  try { ctx = new AC(); } catch { ctx = null; }
  return ctx;
}

/** A short blip: "clock", "approve" or "sent". */
export function blip(kind) {
  if (!feedbackOn()) return;
  const c = audio();
  const notes = CUES[kind];
  if (!c || !notes) return;
  try {
    if (c.state === "suspended") c.resume();
    const t0 = c.currentTime + 0.01;
    notes.forEach(([freq, at, len]) => {
      const osc = c.createOscillator();
      const gain = c.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.0001, t0 + at);
      gain.gain.exponentialRampToValueAtTime(VOLUME, t0 + at + 0.012);
      gain.gain.exponentialRampToValueAtTime(0.0001, t0 + at + len);
      osc.connect(gain).connect(c.destination);
      osc.start(t0 + at);
      osc.stop(t0 + at + len + 0.02);
    });
  } catch { /* audio is a nicety */ }
}

/** The usual pair for a finished action: a vibration and a blip. */
export function cue(kind) {
  haptic(kind === "sent" ? "light" : kind === "reject" ? "warn" : "success");
  blip(kind);
}
