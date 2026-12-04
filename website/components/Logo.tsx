import Image from "next/image";

// The JB mark is black and blue on a white field, so it sits on a white tile on dark surfaces.
export function Logo({ size = 44 }: { size?: number }) {
  return (
    <span className="inline-flex shrink-0 bg-white p-1" style={{ width: size + 8, height: size + 8 }}>
      <Image src="/jb-logo.png" alt="JB Elite" width={size} height={size} priority className="h-full w-full object-contain" />
    </span>
  );
}
