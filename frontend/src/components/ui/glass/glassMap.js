/**
 * The displacement map for GlassSurface's refraction (after React Bits' Glass Surface `generateDisplacementMap`).
 * A lazy chunk: only Chromium at Motion and effects Full ever loads it.
 *
 * Red runs left to right and blue top to bottom, so feDisplacementMap bends the backdrop most at the edges; a soft grey
 * rectangle inset from the edge keeps the middle calm, so text behind the glass stays readable and only the rim refracts.
 */
export function buildGlassMap({ width, height, radius = 20, edge = 0.07, brightness = 50, opacity = 0.93, blur = 11, id = "g" }) {
  const w = Math.max(2, Math.round(width));
  const h = Math.max(2, Math.round(height));
  const r = Math.min(radius, w / 2, h / 2);
  const inset = Math.min(w, h) * (edge * 0.5);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">
<defs>
<linearGradient id="${id}r" x1="100%" y1="0%" x2="0%" y2="0%"><stop offset="0%" stop-color="#0000"/><stop offset="100%" stop-color="red"/></linearGradient>
<linearGradient id="${id}b" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" stop-color="#0000"/><stop offset="100%" stop-color="blue"/></linearGradient>
<filter id="${id}s" filterUnits="userSpaceOnUse" x="0" y="0" width="${w}" height="${h}" color-interpolation-filters="sRGB"><feGaussianBlur stdDeviation="${blur}"/></filter>
</defs>
<rect width="${w}" height="${h}" fill="black"/>
<rect width="${w}" height="${h}" rx="${r}" fill="url(#${id}r)"/>
<rect width="${w}" height="${h}" rx="${r}" fill="url(#${id}b)" style="mix-blend-mode:difference"/>
<rect x="${inset}" y="${inset}" width="${Math.max(0, w - inset * 2)}" height="${Math.max(0, h - inset * 2)}" rx="${r}" fill="hsl(0 0% ${brightness}% / ${opacity})" filter="url(#${id}s)"/>
</svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}
