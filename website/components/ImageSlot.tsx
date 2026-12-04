// PLACEHOLDER image slot. Replaced by a real photograph once the client supplies one (WEB-03).
// Drawn as a flat field with a label so nothing stock or invented appears on the page.
export function ImageSlot({ label, alt, ratio = "4/3" }: { label: string; alt: string; ratio?: string }) {
  return (
    <figure className="m-0">
      <div
        role="img"
        aria-label={alt}
        className="flex w-full items-end bg-steel p-5 text-sm font-medium text-white/85"
        style={{ aspectRatio: ratio }}
      >
        <span className="max-w-xs">{label}</span>
      </div>
    </figure>
  );
}
