/**
 * Glass Surface (after React Bits' Glass Surface), for chrome that floats over content: the top and bottom bars, the
 * sidebar, sheets, menus and toasts. Never on list cards or table rows (blur there costs frames and hurts reading).
 *
 *   <GlassSurface as="nav" bar className="rounded-[28px] p-1.5">...</GlassSurface>
 *
 * The frosted base is CSS (`.glass`, `.glass-bar` and the `--glass-*` tokens in index.css), so it costs nothing to render
 * and follows Motion and effects by itself: Light keeps a lighter blur on the two bars only, Off is a solid surface with
 * no backdrop-filter. At Full on Chromium, which can run an SVG filter on the backdrop, `refract` adds React Bits'
 * displacement-map refraction (red and blue gradients bend the rim; the middle stays calm). WebKit (iPhone, Mac Safari)
 * and Firefox cannot, and keep the frosted glass, never broken glass. The map builder is a lazy chunk.
 *
 * The tint keeps an opacity floor per theme so text on glass keeps 4.5:1 whatever scrolls underneath.
 *
 * Light theme bends the backdrop with one displacement for all three channels: the red/green/blue split that reads as
 * a glass rim on dark showed as a blue band along the bars' edges on the light grey page.
 */
import { forwardRef, useEffect, useId, useRef, useState } from "react";
import { useEffects } from "@/lib/effects";
import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

let engine = null;
/** Chromium only: WebKit and Firefox accept the property but cannot run an SVG filter on the backdrop. */
export function canRefract() {
  if (engine !== null) return engine;
  if (typeof window === "undefined" || typeof document === "undefined") return (engine = false);
  const agent = window.navigator?.userAgent || "";
  const webkit = /AppleWebKit/.test(agent) && !/Chrome|Chromium|Edg\//.test(agent);
  if (webkit || /Firefox\//.test(agent) || /jsdom/i.test(agent)) return (engine = false);
  const probe = document.createElement("div");
  probe.style.backdropFilter = "url(#glass)";
  return (engine = probe.style.backdropFilter !== "");
}

const GlassSurface = forwardRef(function GlassSurface(
  { as: Tag = "div", bar = false, refract = false, radius = 24, distortion = -150, className, style, children, ...props }, ref,
) {
  const { level } = useEffects();
  const mono = useTheme()?.theme === "light";  // no colour split on light (see header)
  const live = refract && level === "full" && canRefract();
  const id = `jb-glass-${useId().replace(/[^a-zA-Z0-9-]/g, "")}`;
  const box = useRef(null);
  const [map, setMap] = useState("");

  useEffect(() => {
    if (!live || !box.current) { setMap(""); return undefined; }
    let alive = true;
    let size = "";
    const build = () => {
      const el = box.current;
      if (!el) return;
      const next = `${el.offsetWidth}x${el.offsetHeight}`;
      if (next === size) return;
      size = next;
      import("./glassMap").then(({ buildGlassMap }) => {
        if (alive) setMap(buildGlassMap({ width: el.offsetWidth, height: el.offsetHeight, radius, id }));
      });
    };
    build();
    const ro = typeof ResizeObserver === "function" ? new ResizeObserver(build) : null;
    ro?.observe(box.current);
    return () => { alive = false; ro?.disconnect(); };
  }, [live, radius, id]);

  const on = live && map;
  return (
    <Tag ref={(el) => { box.current = el; if (typeof ref === "function") ref(el); else if (ref) ref.current = el; }}
         data-glass={on ? "refract" : bar ? "bar" : "frost"}
         className={cn(bar ? "glass-bar" : "glass", className)}
         style={on ? { ...style, WebkitBackdropFilter: `url(#${id}) blur(6px) saturate(1.6)`, backdropFilter: `url(#${id}) blur(6px) saturate(1.6)` } : style}
         {...props}>
      {on && (
        <svg aria-hidden="true" focusable="false" className="pointer-events-none absolute h-0 w-0 overflow-hidden" style={{ position: "absolute" }}>
          <defs>
            <filter id={id} colorInterpolationFilters="sRGB" x="0%" y="0%" width="100%" height="100%">
              <feImage href={map} x="0" y="0" width="100%" height="100%" preserveAspectRatio="none" result="map" />
              {mono ? (
                <feDisplacementMap in="SourceGraphic" in2="map" scale={distortion} xChannelSelector="R" yChannelSelector="G" result="out" />
              ) : (
                <>
                  <feDisplacementMap in="SourceGraphic" in2="map" scale={distortion} xChannelSelector="R" yChannelSelector="G" result="dr" />
                  <feColorMatrix in="dr" type="matrix" values="1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" result="red" />
                  <feDisplacementMap in="SourceGraphic" in2="map" scale={distortion + 10} xChannelSelector="R" yChannelSelector="G" result="dg" />
                  <feColorMatrix in="dg" type="matrix" values="0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0" result="green" />
                  <feDisplacementMap in="SourceGraphic" in2="map" scale={distortion + 20} xChannelSelector="R" yChannelSelector="G" result="db" />
                  <feColorMatrix in="db" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0" result="blue" />
                  <feBlend in="red" in2="green" mode="screen" result="rg" />
                  <feBlend in="rg" in2="blue" mode="screen" result="out" />
                </>
              )}
              <feGaussianBlur in="out" stdDeviation="0.7" />
            </filter>
          </defs>
        </svg>
      )}
      {children}
    </Tag>
  );
});

export default GlassSurface;
