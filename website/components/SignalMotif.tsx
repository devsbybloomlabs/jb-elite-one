// Decorative test-signal trace (a drawn motif, not a photo). Hidden from assistive tech.
export function SignalMotif({ className = "" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 1200 240"
      preserveAspectRatio="none"
      aria-hidden="true"
      focusable="false"
      className={`pointer-events-none h-full w-full ${className}`}
    >
      <path
        d="M0 150 H180 L210 60 L240 200 L270 110 H420 L450 40 L480 190 L510 150 H700 L730 70 L760 170 L790 120 H980 L1010 30 L1040 210 L1070 150 H1200"
        fill="none"
        stroke="#1F99DD"
        strokeWidth="3"
        vectorEffect="non-scaling-stroke"
       
      />
      <path d="M0 120 H1200" stroke="#ffffff" strokeOpacity="0.12" strokeWidth="1" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
