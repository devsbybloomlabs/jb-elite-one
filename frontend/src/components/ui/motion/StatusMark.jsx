/**
 * Status Mark (after React Bits' StatusMark): one small glyph that morphs between states, for task status (Not started
 * ring, In progress arc, Done check), approval steps, offline outbox items (queued, sending, delivered) and integration
 * health.
 *
 *   <StatusMark status="running" label="In progress" />      // pending | running | done | failed
 *   <StatusMark status="running" progress={0.4} />           // a determinate arc
 *
 * The ring is one SVG circle whose dash pattern changes: dashed when pending, an arc that turns while running (or fills
 * to `progress`), whole when done or failed, with a check or a cross drawn in. React Bits animates the dash with
 * `motion/react`; here CSS transitions and one spin keyframe do it. It is an image with a name (`role="img"`), so a
 * screen reader hears the state. Light and Off: the final glyph, no morph and no spin.
 */
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const NAMES = { pending: "Not started", running: "In progress", done: "Done", failed: "Failed" };
const R = 9;
const C = 2 * Math.PI * R;

export default function StatusMark({ status = "pending", progress, label, size = 20, strokeWidth = 2, className, showLabel = false, ...rest }) {
  const { reduced } = useEffects();
  const s = NAMES[status] ? status : "pending";
  const determinate = s === "running" && Number.isFinite(progress);
  const arc = s === "pending" ? null : s === "running" ? (determinate ? Math.max(0, Math.min(1, progress)) : 0.68) : 1;
  const dash = arc === null ? `${C / 16} ${C / 16}` : `${arc * C} ${C}`;
  const tone = s === "done" ? "text-emerald-400" : s === "failed" ? "text-red-400" : s === "running" ? "text-jb" : "text-white/40";
  const name = label || NAMES[s];
  const ease = reduced ? undefined : "stroke-dasharray 0.24s cubic-bezier(0.23,1,0.32,1), opacity 0.2s";
  return (
    <span role="img" aria-label={name} data-status={s} className={cn("inline-flex items-center gap-2", tone, className)} {...rest}>
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden className="shrink-0">
        <g className={cn(s === "running" && !determinate && !reduced && "jb-mark-spin")} style={{ transformOrigin: "12px 12px" }}>
          <circle cx="12" cy="12" r={R} stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round"
                  strokeDasharray={dash} transform="rotate(-90 12 12)" style={{ transition: ease }}
                  fill={s === "done" || s === "failed" ? "currentColor" : "none"} fillOpacity={0.08} />
        </g>
        {s === "done" && (
          <path d="M8 12.5l2.6 2.6L16.2 9.4" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" pathLength="1"
                className={cn(!reduced && "jb-mark-draw")} />
        )}
        {s === "failed" && (
          <path d="M9.2 9.2l5.6 5.6M14.8 9.2l-5.6 5.6" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" pathLength="1"
                className={cn(!reduced && "jb-mark-draw")} />
        )}
      </svg>
      {showLabel && <span className="text-[13px] text-white/75">{name}</span>}
    </span>
  );
}
