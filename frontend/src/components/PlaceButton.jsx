/**
 * A place line that opens the location inside the app (P14B): a Leaflet map with the pin, the GPS accuracy circle and
 * the office or site outline, beside the photo taken there. Replaces the old links out to openstreetmap.org.
 */
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { MapPin } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/shadcn/dialog";
import { Link } from "react-router-dom";
import { accuracyNote, placeHref, placeLine } from "@/lib/place";

const MapView = lazy(() => import("@/components/MapView"));

const R = 111320; // metres per degree of latitude

function extent(geo) {
  const pts = [[geo.lat, geo.lng]];
  const grow = (lat, lng, r) => {
    const dLat = r / R, dLng = r / (R * Math.max(0.2, Math.cos((lat * Math.PI) / 180)));
    pts.push([lat + dLat, lng + dLng], [lat - dLat, lng - dLng]);
  };
  if (geo.accuracy_m) grow(geo.lat, geo.lng, Math.min(geo.accuracy_m, 2000));
  const f = geo.fence;
  if (f?.polygon?.length) f.polygon.forEach(([lng, lat]) => pts.push([lat, lng]));
  else if (f?.lat != null && f.radius_m) grow(f.lat, f.lng, f.radius_m);
  return pts;
}

export function LocationDialog({ open, onOpenChange, geo, photoUrl, title = "Where this was", who, when }) {
  if (!geo) return null;
  const f = geo.fence;
  const acc = accuracyNote(geo);
  const customerHref = placeHref(geo);
  const circles = [];
  if (geo.accuracy_m) circles.push({ lat: geo.lat, lng: geo.lng, radius: geo.accuracy_m, color: "#F5A524", fill: 0.12 });
  if (f && !f.polygon?.length && f.lat != null && f.radius_m) circles.push({ lat: f.lat, lng: f.lng, radius: f.radius_m, color: "#1F99DD", dashed: true });
  const polygons = f?.polygon?.length ? [{ positions: f.polygon.map(([lng, lat]) => [lat, lng]) }] : [];
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] overflow-y-auto border-white/10 bg-ink-800 text-white sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription className="text-white/60">
            {[who, when, acc?.text].filter(Boolean).join(" · ")}
          </DialogDescription>
        </DialogHeader>
        <p className="flex items-center gap-1.5 text-[15px] font-semibold text-white" data-testid="place-label">
          <MapPin size={15} className="shrink-0 text-jb-soft" aria-hidden />
          {customerHref ? <Link to={customerHref} className="text-jb-soft hover:underline">{placeLine(geo)}</Link> : placeLine(geo)}
        </p>
        <div className={photoUrl ? "grid gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]" : ""}>
          <Suspense fallback={<div className="h-[360px] animate-pulse rounded-2xl bg-inset" />}>
            <MapView label="Location map" height={360} bounds={extent(geo)}
              markers={[{ key: "pin", lat: geo.lat, lng: geo.lng, color: "#1F99DD", radius: 9, ring: "#ffffff" }]}
              circles={circles} polygons={polygons} />
          </Suspense>
          {photoUrl && (
            <figure className="overflow-hidden rounded-2xl bg-black">
              <img src={photoUrl} alt="Taken at this location" className="h-full max-h-[360px] w-full object-cover" />
            </figure>
          )}
        </div>
        <p className="text-[13px] text-white/60">
          {f ? <>Dashed outline: {f.name}. </> : null}
          {geo.accuracy_m ? "Amber circle: how far off the GPS fix could be." : "No accuracy was recorded for this fix."}
        </p>
      </DialogContent>
    </Dialog>
  );
}

/**
 * A small picture of the place for a post (P17B): the pin and the accuracy circle on a map that does not move, rounded,
 * and one tap opens the in-app map. The map is only built when the post scrolls into view, so a long feed stays light.
 */
export function PlacePreview({ geo, photoUrl, who, when, title, className = "" }) {
  const [open, setOpen] = useState(false);
  const [seen, setSeen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || seen) return undefined;
    if (!("IntersectionObserver" in window)) { setSeen(true); return undefined; }
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect(); } }, { rootMargin: "240px" });
    io.observe(el);
    return () => io.disconnect();
  }, [seen]);
  if (!geo || geo.lat == null) return null;
  const circles = geo.accuracy_m ? [{ lat: geo.lat, lng: geo.lng, radius: geo.accuracy_m, color: "#F5A524", fill: 0.14 }] : [];
  return (
    <>
      <button ref={ref} type="button" onClick={() => setOpen(true)} aria-label={`Open the map: ${placeLine(geo)}`} data-testid="place-preview"
        className={`relative block h-[132px] w-full overflow-hidden rounded-2xl bg-inset text-left transition active:scale-[0.99] ${className}`}>
        {seen && (
          <Suspense fallback={null}>
            <div className="pointer-events-none absolute inset-0" aria-hidden>
              <MapView still label="Location preview" height={132} bounds={extent(geo)}
                markers={[{ key: "pin", lat: geo.lat, lng: geo.lng, color: "#1F99DD", radius: 8, ring: "#ffffff" }]} circles={circles} />
            </div>
          </Suspense>
        )}
      </button>
      {open && <LocationDialog open onOpenChange={setOpen} geo={geo} photoUrl={photoUrl} who={who} when={when} title={title} />}
    </>
  );
}

/** Button-styled place line. `photoUrl` shows the photo beside the map. */
export default function PlaceButton({ geo, photoUrl, who, when, title, className = "", showAccuracy = true, variant }) {
  const [open, setOpen] = useState(false);
  if (!geo || geo.lat == null) return null;
  const acc = showAccuracy ? accuracyNote(geo) : null;
  if (variant === "link") {
    // phone feed: "Near" in plain text, then a pin and the place as a JB-blue link, then the accuracy in brackets
    const line = placeLine(geo);
    const m = /^(Near|At) (.*)$/.exec(line);
    return (
      <>
        <span className={`text-[13px] leading-snug text-white/70 ${className}`}>
          {m ? `${m[1]} ` : ""}
          <button type="button" data-compact="" onClick={() => setOpen(true)} aria-label={`Show on map: ${line}`}
            className="inline-flex max-w-full items-baseline gap-1 text-left font-semibold text-jb-soft active:opacity-60">
            <MapPin size={13} className="relative top-[2px] shrink-0" aria-hidden /><span>{m ? m[2] : line}</span>
          </button>
          {acc && <span className={acc.vague ? "text-amber-300" : "text-white/55"}> (accuracy: {Math.round(geo.accuracy_m)}m)</span>}
        </span>
        {open && <LocationDialog open onOpenChange={setOpen} geo={geo} photoUrl={photoUrl} who={who} when={when} title={title} />}
      </>
    );
  }
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} aria-label={`Show on map: ${placeLine(geo)}`}
        className={`inline-flex max-w-full items-center gap-1 text-left text-[13px] text-white/55 hover:text-white ${className}`}>
        <MapPin size={13} className="shrink-0" aria-hidden />
        <span className="min-w-0 truncate">{placeLine(geo)}</span>
        {/* SALES-24: "· 0 m" read as a distance; say it is the GPS accuracy */}
        {acc && <span className={acc.vague ? "shrink-0 text-amber-300" : "shrink-0"}>· {acc.text}</span>}
      </button>
      {open && <LocationDialog open onOpenChange={setOpen} geo={geo} photoUrl={photoUrl} who={who} when={when} title={title} />}
    </>
  );
}
