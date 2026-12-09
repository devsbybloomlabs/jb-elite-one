/**
 * Animated Tooltip (after Aceternity's) on an overlapping avatar stack: hovering, focusing or tapping a face lifts it and
 * springs a name card above it that leans with the pointer. Each face is a button with the person's name as its
 * accessible name, so keyboard and screen readers get the same list. Extra people collapse into a "+n" bubble.
 *
 *   <AvatarStack people={[{ id, name, sub }]} max={6} label="Clocked in now" />
 *
 * Used on Home's "Who's in today". Reduced motion: the card appears without the spring or the lean.
 */
import { useState } from "react";
import { AnimatePresence, motion, useMotionValue, useReducedMotion, useSpring, useTransform } from "motion/react";
import { Avatar } from "@/components/feed/StoryCard";

function Face({ p, size, z }) {
  const [open, setOpen] = useState(false);
  const still = useReducedMotion();
  const x = useMotionValue(0);
  const spring = { stiffness: 120, damping: 10 };
  const rotate = useSpring(useTransform(x, [-50, 50], [-12, 12]), spring);
  const shift = useSpring(useTransform(x, [-50, 50], [-14, 14]), spring);
  const move = (e) => { if (still) return; const r = e.currentTarget.getBoundingClientRect(); x.set(e.clientX - r.left - r.width / 2); };
  return (
    <li className="relative -ml-2.5 first:ml-0" style={{ zIndex: open ? 50 : z }}>
      <button type="button" aria-label={p.sub ? `${p.name}, ${p.sub}` : p.name}
        onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)} onMouseMove={move}
        onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
        className="block rounded-full ring-2 ring-ink-800 transition-transform duration-200 hover:-translate-y-0.5 hover:scale-105 focus-visible:outline-none focus-visible:ring-jb motion-reduce:transition-none motion-reduce:hover:transform-none" data-compact="">
        <Avatar name={p.name} userId={p.id} size={size} />
      </button>
      <AnimatePresence>
        {open && (
          <motion.span role="tooltip" aria-hidden="true"
            initial={{ opacity: 0, y: still ? 0 : 12, scale: still ? 1 : 0.7 }}
            animate={{ opacity: 1, y: 0, scale: 1, transition: still ? { duration: 0 } : { type: "spring", stiffness: 260, damping: 14 } }}
            exit={{ opacity: 0, y: still ? 0 : 8, scale: still ? 1 : 0.8, transition: { duration: 0.12 } }}
            style={still ? undefined : { translateX: shift, rotate }}
            className="pointer-events-none absolute bottom-full left-1/2 mb-2 whitespace-nowrap">
            <span className="surface-raised relative -left-1/2 flex flex-col items-center rounded-xl bg-panel px-3 py-1.5 shadow-xl shadow-black/30">
              <span className="text-[13px] font-semibold text-white">{p.name}</span>
              {p.sub && <span className="text-[11px] text-white/55">{p.sub}</span>}
              <span aria-hidden className="absolute -bottom-px left-1/2 h-px w-2/3 -translate-x-1/2 bg-gradient-to-r from-transparent via-jb to-transparent" />
            </span>
          </motion.span>
        )}
      </AnimatePresence>
    </li>
  );
}

export default function AvatarStack({ people = [], max = 6, size = 32, label }) {
  if (!people.length) return null;
  const shown = people.slice(0, max);
  const rest = people.length - shown.length;
  return (
    <ul aria-label={label} className="flex items-center pl-0.5">
      {shown.map((p, i) => <Face key={p.id || p.name} p={p} size={size} z={shown.length - i} />)}
      {rest > 0 && (
        <li className="-ml-2.5" style={{ zIndex: 0 }}>
          <span style={{ width: size, height: size }} className="grid place-items-center rounded-full bg-white/[0.1] text-[11px] font-bold text-white/75 ring-2 ring-ink-800">+{rest}</span>
        </li>
      )}
    </ul>
  );
}
