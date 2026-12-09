"use client";

// Adapted from Aceternity UI "Background Beams" (ui.aceternity.com/components/background-beams).
// JB version: fewer beams (cheaper on phones), JB blue only, deterministic timing, static under reduced motion.
// Decorative: hidden from assistive tech, never takes pointer events.
import { memo } from "react";
import { LazyMotion, domAnimation, useReducedMotion } from "motion/react";
import * as m from "motion/react-m";

const COUNT = 50;
// The original 50 beams follow one curve, each shifted 7px right and 8px up.
const beam = (i: number) => {
  const dx = 7 * i;
  const dy = -8 * i;
  const p = (x: number, y: number) => `${x + dx} ${y + dy}`;
  return `M${p(-380, -189)}C${p(-380, -189)} ${p(-312, 216)} ${p(152, 343)}C${p(616, 470)} ${p(684, 875)} ${p(684, 875)}`;
};
const ALL = Array.from({ length: COUNT }, (_, i) => beam(i));
// Stable pseudo-random per beam so the server and client agree and reloads look the same.
const rand = (i: number, salt: number) => {
  const x = Math.sin(i * 12.9898 + salt * 78.233) * 43758.5453;
  return x - Math.floor(x);
};

// `every`: animate one beam in this many (4 on desktop, 8 on phones): enough light, a fraction of the work.
function BackgroundBeamsImpl({ className = "", every = 4 }: { className?: string; every?: number }) {
  const reduce = useReducedMotion();
  const LIT = ALL.filter((_, i) => i % every === 1);
  return (
    <LazyMotion features={domAnimation} strict>
      <div aria-hidden="true" className={`pointer-events-none absolute inset-0 ${className}`}>
        <svg
          className="absolute inset-0 h-full w-full"
          width="100%"
          height="100%"
          viewBox="0 0 696 316"
          preserveAspectRatio="xMidYMid slice"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          focusable="false"
        >
          <path d={ALL.join("")} stroke="url(#jb-beams-base)" strokeOpacity="0.07" strokeWidth="0.5" />
          {!reduce &&
            LIT.map((d, i) => (
              <path key={d} d={d} stroke={`url(#jb-beam-${i})`} strokeOpacity="0.9" strokeWidth="0.8" />
            ))}
          <defs>
            {!reduce &&
              LIT.map((_, i) => (
                <m.linearGradient
                  id={`jb-beam-${i}`}
                  key={i}
                  initial={{ x1: "0%", x2: "0%", y1: "0%", y2: "0%" }}
                  animate={{ x1: ["0%", "100%"], x2: ["0%", "95%"], y1: ["0%", "100%"], y2: ["0%", `${93 + rand(i, 1) * 8}%`] }}
                  transition={{ duration: 10 + rand(i, 2) * 10, ease: "easeInOut", repeat: Infinity, delay: rand(i, 3) * 4 }}
                >
                  <stop stopColor="#1F99DD" stopOpacity="0" />
                  <stop stopColor="#1F99DD" />
                  <stop offset="40%" stopColor="#7CC8F0" />
                  <stop offset="100%" stopColor="#1F99DD" stopOpacity="0" />
                </m.linearGradient>
              ))}
            <radialGradient
              id="jb-beams-base"
              cx="0"
              cy="0"
              r="1"
              gradientUnits="userSpaceOnUse"
              gradientTransform="translate(352 34) rotate(90) scale(555 1560.62)"
            >
              <stop offset="0.07" stopColor="#ffffff" />
              <stop offset="0.24" stopColor="#ffffff" />
              <stop offset="0.44" stopColor="#ffffff" stopOpacity="0" />
            </radialGradient>
          </defs>
        </svg>
      </div>
    </LazyMotion>
  );
}

export const BackgroundBeams = memo(BackgroundBeamsImpl);
export default BackgroundBeams;
