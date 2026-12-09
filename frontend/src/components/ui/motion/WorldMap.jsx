/**
 * World Map (after Aceternity's, on dotted-map's dots, pre-generated into worldDots.js so nothing runs at load):
 * a dotted map with the offices pinned in JB blue and curved lines drawing in between them, then a slow pulse on each
 * office. Load it lazily (it is a separate chunk): `const WorldMap = lazy(() => import("@/components/ui/motion/WorldMap"))`.
 *
 *   <WorldMap places={[{ key, label, lat, lng }]} links={[["PH", "SG"], ...]} />
 *
 * The dots take the theme's foreground colour, so the map reads in light and dark. Reduced motion: the lines are
 * drawn and nothing pulses. The map is decoration with a text list beside it, so it is aria-hidden.
 */
import { DOTS, H, LAT_BOT, LAT_TOP, LON0, SPAN, W } from "./worldDots";

const rad = (d) => (d * Math.PI) / 180;
const merc = (lat) => Math.log(Math.tan(Math.PI / 4 + rad(lat) / 2));
export function project(lat, lng) {
  const lon = (((lng - LON0) % 360) + 360) % 360;
  return { x: (lon / SPAN) * W, y: ((merc(LAT_TOP) - merc(lat)) / (merc(LAT_TOP) - merc(LAT_BOT))) * H };
}
const arc = (a, b) => {
  const mx = (a.x + b.x) / 2;
  const lift = Math.min(120, Math.hypot(b.x - a.x, b.y - a.y) * 0.35);
  return `M${a.x} ${a.y} Q${mx} ${Math.min(a.y, b.y) - lift} ${b.x} ${b.y}`;
};

export default function WorldMap({ places = [], links = [], className = "" }) {
  const at = Object.fromEntries(places.map((p) => [p.key, project(p.lat, p.lng)]));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} aria-hidden="true" className={`jb-worldmap block h-auto w-full ${className}`}>
      <defs>
        <linearGradient id="jb-arc" x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stopColor="#1F99DD" stopOpacity="0.2" />
          <stop offset="0.5" stopColor="#1F99DD" stopOpacity="1" />
          <stop offset="1" stopColor="#1F99DD" stopOpacity="0.2" />
        </linearGradient>
      </defs>
      <path d={DOTS} stroke="rgb(var(--fg) / 0.22)" strokeWidth="2.6" strokeLinecap="round" fill="none" />
      {links.map(([a, b], i) => at[a] && at[b] && (
        <path key={`${a}-${b}`} d={arc(at[a], at[b])} pathLength="1" fill="none" stroke="url(#jb-arc)" strokeWidth="1.6"
          className="jb-arc" style={{ animationDelay: `${300 + i * 380}ms` }} />
      ))}
      {places.map((p, i) => {
        const { x, y } = at[p.key];
        return (
          <g key={p.key}>
            <circle cx={x} cy={y} r="9" fill="#1F99DD" className="jb-pin-pulse" style={{ animationDelay: `${i * 400}ms` }} />
            <circle cx={x} cy={y} r="3.6" fill="#1F99DD" />
            <text x={x} y={y - 9} textAnchor="middle" fontSize="13" fontWeight="700" fill="rgb(var(--fg) / 0.8)">{p.label}</text>
          </g>
        );
      })}
    </svg>
  );
}
