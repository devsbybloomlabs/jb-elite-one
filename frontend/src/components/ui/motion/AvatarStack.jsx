/**
 * Animated Tooltip (after Aceternity's) on an overlapping avatar stack: hovering, focusing or tapping a face lifts it and
 * springs a name card above it that leans with the pointer. Each face is a button with the person's name as its
 * accessible name, so keyboard and screen readers get the same list. Extra people collapse into a "+n" bubble.
 *
 *   <AvatarStack people={[{ id, name, sub }]} max={6} label="Clocked in now" />
 *
 * Used on Home's "Who's in today". CSS only, so Home loads no motion library. Reduced motion: no spring, no lean.
 */
import { useState } from "react";
import { Avatar } from "@/components/feed/StoryCard";

// CSS only (index.css .jb-tip): a springy rise and a lean that follows the pointer, so Home never loads a motion library
function Face({ p, size, z }) {
  const [open, setOpen] = useState(false);
  const move = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    const lean = Math.max(-1, Math.min(1, (e.clientX - r.left - r.width / 2) / (r.width / 2)));
    e.currentTarget.parentElement.style.setProperty("--lean", lean.toFixed(2));
  };
  return (
    <li className="relative -ml-2.5 first:ml-0" style={{ zIndex: open ? 50 : z }}>
      <button type="button" aria-label={p.sub ? `${p.name}, ${p.sub}` : p.name}
        onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)} onMouseMove={move}
        onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
        className="block rounded-full ring-2 ring-ink-800 transition-transform duration-200 hover:-translate-y-0.5 hover:scale-105 focus-visible:outline-none focus-visible:ring-jb motion-reduce:transition-none motion-reduce:hover:transform-none" data-compact="">
        <Avatar name={p.name} userId={p.id} size={size} />
      </button>
      {open && (
        <span role="tooltip" aria-hidden="true" className="jb-tip pointer-events-none absolute bottom-full left-1/2 mb-2 whitespace-nowrap">
          <span className="surface-raised relative flex flex-col items-center rounded-xl bg-panel px-3 py-1.5 shadow-xl shadow-black/30">
            <span className="text-[13px] font-semibold text-white">{p.name}</span>
            {p.sub && <span className="text-[11px] text-white/55">{p.sub}</span>}
            <span aria-hidden className="absolute -bottom-px left-1/2 h-px w-2/3 -translate-x-1/2 bg-gradient-to-r from-transparent via-jb to-transparent" />
          </span>
        </span>
      )}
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
