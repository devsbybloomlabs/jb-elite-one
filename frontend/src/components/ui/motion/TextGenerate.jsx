/**
 * Text Generate Effect (after Aceternity's): the words of a fresh answer come in one after another, each fading up out of
 * a light blur. Every word is in the DOM from the start (only its look animates), so screen readers, copy and tests get
 * the whole text at once. The whole reveal is held under about a second however long the text is; `onDone` fires at
 * the end. Used by JB AI's answers (pages/assistant/AceChat.jsx) and the morning brief on Home.
 * Reduced motion: the text is simply there and onDone fires at once.
 */
import { useEffect, useMemo, useRef } from "react";
import { prefersReducedMotion } from "@/lib/motion";

const WORD_MS = 380;   // one word's fade
const TOTAL_MS = 900;  // the last word starts by about here

export default function TextGenerate({ text, onDone, className }) {
  const parts = useMemo(() => String(text || "").split(/(\s+)/), [text]);
  const words = parts.filter((p) => p && !/^\s+$/.test(p)).length;
  const step = words > 1 ? Math.min(45, TOTAL_MS / words) : 0;
  const still = useMemo(prefersReducedMotion, []);
  const done = useRef(onDone);
  done.current = onDone;
  useEffect(() => {
    if (still) { done.current?.(); return undefined; }
    const t = setTimeout(() => done.current?.(), Math.round(step * words + WORD_MS));
    return () => clearTimeout(t);
  }, [still, step, words]);
  if (still) return <span className={className}>{text}</span>;
  let i = 0;
  return (
    <span className={className}>
      {parts.map((p, k) => (!p || /^\s+$/.test(p) ? p : (
        // eslint-disable-next-line no-plusplus
        <span key={k} className="jb-word" style={{ animationDelay: `${Math.round(step * i++)}ms` }}>{p}</span>
      )))}
    </span>
  );
}
