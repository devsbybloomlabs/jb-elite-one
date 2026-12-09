/** Leaflet with the heat-map plugin. leaflet.heat expects a global L, so it is set before the plugin loads. */
import L from "leaflet";
import "leaflet/dist/leaflet.css";

window.L = L;
const style = document.createElement("style");
style.textContent = ".jb-dark-tiles{filter:invert(1) hue-rotate(180deg) brightness(.9) contrast(.85) saturate(.6)}";
document.head.appendChild(style);
require("leaflet.heat");

// INT-04: map tiles are swappable per environment. An admin pastes a licensed provider's tile address in Control Room >
// Integrations > Map tiles (see lib/runtimeConfig.js); REACT_APP_MAP_TILES_URL is the build-time fallback.
// Default: OpenStreetMap standard tiles, darkened with a CSS filter (fine for dev and demos; production needs a
// licensed provider, see docs/CLIENT-BLOCKERS.md).
export const OSM_TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
export const TILES_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

export default L;
