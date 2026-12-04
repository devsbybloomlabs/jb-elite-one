import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;
const TOKEN_KEY = "jb_token";

export const getToken = () => {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
};
export const setToken = (t) => {
  try { t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY); } catch { /* private mode */ }
};

export const api = axios.create({ baseURL: API, timeout: 60000 }); // no spinner forever if the server hangs

api.interceptors.request.use((config) => {
  const t = getToken();
  if (t) config.headers.Authorization = `Bearer ${t}`;
  return config;
});

api.interceptors.response.use(
  (r) => r,
  (err) => {
    const status = err.response?.status;
    const onAuthPage = window.location.pathname.startsWith("/login") || window.location.pathname.startsWith("/portal");
    if (status === 401 && !onAuthPage && !err.config.url.startsWith("/auth/login")) {
      setToken(null);
      window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
    }
    if (status === 403 && err.response?.data?.detail === "mfa_setup_required" && window.location.pathname !== "/mfa-setup") {
      window.location.assign("/mfa-setup");
    }
    return Promise.reject(err);
  }
);

export const errorText = (err, fallback = "Something went wrong. Try again.") => {
  const d = err?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    return d.map((x) => {
      const loc = x.loc || [];
      const field = String(loc.at(-1) ?? "").replace(/_/g, " ");
      const msg = (x.msg || "").replace(/^String should have at least (\d+) characters?$/, "needs at least $1 characters")
        .replace(/^Input should be greater than 0$/, "must be at least 1").replace(/^Value error, /, "");
      // name the row for list fields, e.g. ["body","minutes","action_items",1,"text"] -> "Action item 2, text"
      const i = loc.findIndex((p) => typeof p === "number");
      const row = i > 0 ? `${String(loc[i - 1]).replace(/_/g, " ").replace(/ies$/, "y").replace(/s$/, "")} ${loc[i] + 1}, ` : "";
      const name = `${row}${field}`.trim();
      return field && field !== "body" ? `${name.charAt(0).toUpperCase()}${name.slice(1)}: ${msg}` : msg;
    }).join("; ");
  }
  if (!err?.response) return "Can't reach the server. Check your connection.";
  return fallback;
};

/** Opens an export download in a new tab (the token rides in the query string only for /export and /files). */
export const exportUrl = (dataset, format = "csv") =>
  `${API}/export/${dataset}?format=${format}&token=${encodeURIComponent(getToken() || "")}`;


/* ---------- Customer portal (P8a): its own token so a staff session and a portal session never mix ---------- */
const PORTAL_TOKEN_KEY = "jb_portal_token";
export const getPortalToken = () => {
  try { return localStorage.getItem(PORTAL_TOKEN_KEY); } catch { return null; }
};
export const setPortalToken = (t) => {
  try { t ? localStorage.setItem(PORTAL_TOKEN_KEY, t) : localStorage.removeItem(PORTAL_TOKEN_KEY); } catch { /* private mode */ }
};

export const portalApi = axios.create({ baseURL: `${API}/portal`, timeout: 60000 });
portalApi.interceptors.request.use((config) => {
  const t = getPortalToken();
  if (t) config.headers.Authorization = `Bearer ${t}`;
  return config;
});
const PORTAL_PUBLIC = ["/portal/login", "/portal/request-access", "/portal/set-password"];
portalApi.interceptors.response.use(
  (r) => r,
  (err) => {
    const path = window.location.pathname;
    if (err.response?.status === 401 && !PORTAL_PUBLIC.some((p) => path.startsWith(p))) {
      setPortalToken(null);
      window.location.assign(`/portal/login?next=${encodeURIComponent(path)}`);
    }
    return Promise.reject(err);
  }
);
