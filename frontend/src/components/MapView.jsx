import { useEffect } from "react";
import { Circle, CircleMarker, MapContainer, Popup, TileLayer, useMap } from "react-leaflet";
import L, { DARKEN_TILES, TILES_ATTRIBUTION, TILES_URL } from "@/lib/leaflet";

function HeatLayer({ points }) {
  const map = useMap();
  useEffect(() => {
    if (!points?.length) return undefined;
    const layer = L.heatLayer(points, { radius: 38, blur: 28, maxZoom: 11, minOpacity: 0.35,
      gradient: { 0.2: "#0F5E8C", 0.45: "#1F99DD", 0.7: "#F5A524", 1: "#F31260" } });
    layer.addTo(map);
    return () => { map.removeLayer(layer); };
  }, [map, points]);
  return null;
}

function FitBounds({ bounds }) {
  const map = useMap();
  const key = JSON.stringify(bounds);
  useEffect(() => {
    const b = JSON.parse(key);
    if (b.length === 1) map.setView(b[0], 14);
    else if (b.length > 1) map.fitBounds(b, { padding: [36, 36], maxZoom: 13 });
  }, [map, key]);
  return null;
}

/**
 * markers: [{ key, lat, lng, color, radius, ring, popup }]; heat: [[lat, lng, weight]]; circles: [{ lat, lng, radius, color }]
 */
export default function MapView({ markers = [], heat, circles = [], height = 480, label = "Map" }) {
  const pts = markers.filter((m) => m.lat != null && m.lng != null);
  const bounds = pts.map((m) => [m.lat, m.lng]);
  return (
    <div role="region" aria-label={label} className="relative isolate z-0 overflow-hidden rounded-2xl border border-white/10" style={{ height }}>
      <MapContainer center={[12.5, 112]} zoom={4} scrollWheelZoom preferCanvas style={{ height: "100%", width: "100%", background: "#0A0A0B" }}>
        <TileLayer url={TILES_URL} attribution={TILES_ATTRIBUTION} className={DARKEN_TILES ? "jb-dark-tiles" : undefined} />
        {heat && <HeatLayer points={heat} />}
        {circles.map((c, i) => (
          <Circle key={`c${i}`} center={[c.lat, c.lng]} radius={c.radius} pathOptions={{ color: c.color || "#1F99DD", weight: 1, fillOpacity: 0.08 }} />
        ))}
        {pts.map((m) => (
          <CircleMarker key={m.key} center={[m.lat, m.lng]} radius={m.radius || 7}
            pathOptions={{ color: m.ring || "#ffffff", weight: m.ring ? 3 : 1, fillColor: m.color || "#1F99DD", fillOpacity: 0.85 }}>
            {m.popup && <Popup>{m.popup}</Popup>}
          </CircleMarker>
        ))}
        <FitBounds bounds={bounds} />
      </MapContainer>
    </div>
  );
}
