// Drawn test-signal traces for the Services before/after slider. Illustrations, not measured data.
// The same square pulse train twice: "before" with drift, ringing and noise, "after" clean. Deterministic, no randomness.

const W = 1200;
const H = 500;
const GRID = Array.from({ length: 11 }, (_, i) => (i * W) / 10);

// High at 150, low at 330, one pulse every 240px.
const level = (x: number) => (Math.floor((x + 60) / 120) % 2 === 0 ? 330 : 150);

function cleanPath() {
  let d = `M0 ${level(0)}`;
  for (let x = 60; x <= W; x += 120) d += ` H${x} V${level(x + 1)}`;
  return d + ` H${W}`;
}

function noisyPath() {
  let d = "";
  for (let x = 0; x <= W; x += 4) {
    const edge = (x + 60) % 120;
    const ring = edge < 40 ? Math.sin(edge * 0.9) * (40 - edge) * 0.9 : 0; // overshoot after each edge
    const noise = Math.sin(x * 0.37) * 7 + Math.sin(x * 1.13) * 5 + Math.sin(x * 2.71) * 3;
    const drift = Math.sin(x / 190) * 26;
    const y = level(x) + ring * (level(x) === 150 ? 1 : -1) + noise + drift;
    d += `${x === 0 ? "M" : " L"}${x} ${y.toFixed(1)}`;
  }
  return d;
}

function Frame({ children }: { children: React.ReactNode }) {
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="h-full w-full" aria-hidden="true" focusable="false">
      <rect width={W} height={H} fill="#0B0C0E" />
      {GRID.map((x) => (
        <path key={x} d={`M${x} 0 V${H}`} stroke="#ffffff" strokeOpacity="0.07" vectorEffect="non-scaling-stroke" />
      ))}
      {[100, 200, 300, 400].map((y) => (
        <path key={y} d={`M0 ${y} H${W}`} stroke="#ffffff" strokeOpacity="0.07" vectorEffect="non-scaling-stroke" />
      ))}
      {children}
    </svg>
  );
}

export function NoisyTrace() {
  return (
    <Frame>
      <path d={noisyPath()} fill="none" stroke="#ffffff" strokeOpacity="0.75" strokeWidth="2" vectorEffect="non-scaling-stroke" />
    </Frame>
  );
}

export function CleanTrace() {
  return (
    <Frame>
      <path d={cleanPath()} fill="none" stroke="#1F99DD" strokeWidth="3" vectorEffect="non-scaling-stroke" />
    </Frame>
  );
}
