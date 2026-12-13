import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;
const TOKEN_KEY = "jb_token";

export const getToken = () => {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
};
export const setToken = (t) => {
  try { t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY); } catch { /* private mode */ }
  if (!t) setMedia(null);
};

/* P24 (SEC-B-10): URLs the browser opens itself (photos, downloads, the live stream) carry a 30-minute media token that
   only opens those GET paths, never the session's access token. Refreshed after sign-in and every 20 minutes. */
const MEDIA_KEY = "jb_media";
let media = (() => { try { return JSON.parse(localStorage.getItem(MEDIA_KEY)); } catch { return null; } })();
function setMedia(m) {
  media = m;
  try { m ? localStorage.setItem(MEDIA_KEY, JSON.stringify(m)) : localStorage.removeItem(MEDIA_KEY); } catch { /* private mode */ }
}
export const getMediaToken = () => (media && media.until > Date.now() ? media.token : "");
export async function refreshMediaToken() {
  if (!getToken()) return "";
  const { data } = await api.post("/auth/media-token");
  setMedia({ token: data.token, until: Date.now() + (data.expires_in - 120) * 1000 });
  return data.token;
}
const q = () => encodeURIComponent(getMediaToken());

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
    if (status === 401 && !onAuthPage && !err.config.url.startsWith("/auth/login") && !err.config.url.startsWith("/auth/logout")) {
      setToken(null);
      window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
    }
    if (status === 403 && err.response?.data?.detail === "mfa_setup_required" && window.location.pathname !== "/mfa-setup") {
      window.location.assign("/mfa-setup");
    }
    return Promise.reject(err);
  }
);

/* One place that turns validation errors into plain wording (PLT-01): "value_minor" -> "Value",
   "Field required" -> "is required", "Input should be greater than or equal to 0" -> "must be at least 0". */
const FIELD_LABELS = { pct: "%", qty: "quantity", sku: "SKU", po: "PO", id: "ID", email: "email" };

const fieldLabel = (key) => String(key).replace(/_minor$/, "").replace(/_(id|code)$/, "").split("_")
  .map((w) => FIELD_LABELS[w] ?? w).join(" ").replace(/ %$/, " %");

const money = (n) => (Number(n) / 100).toLocaleString("en-US", { maximumFractionDigits: 2 });

const plainMessage = (msg, isMoney) => {
  const num = (n) => (isMoney ? money(n) : Number(n).toLocaleString("en-US"));
  return (msg || "")
    .replace(/^Value error, /, "")
    .replace(/^Field required$/, "is required")
    .replace(/^Input should be greater than or equal to (-?[\d.]+)$/, (_, n) => `must be at least ${num(n)}`)
    .replace(/^Input should be greater than (-?[\d.]+)$/, (_, n) => (!isMoney && Number(n) === 0 ? "must be at least 1" : `must be more than ${num(n)}`))
    .replace(/^Input should be less than or equal to (-?[\d.]+)$/, (_, n) => `must be at most ${num(n)}`)
    .replace(/^Input should be less than (-?[\d.]+)$/, (_, n) => `must be less than ${num(n)}`)
    .replace(/^String should have at least (\d+) characters?$/, "needs at least $1 characters")
    .replace(/^String should have at most (\d+) characters?$/, "can have at most $1 characters")
    .replace(/^String should match pattern .*$/, "isn't in the right format")
    .replace(/^Input should be a valid (integer|number).*$/, "must be a number")
    .replace(/^Input should be a valid date.*$/, "must be a valid date")
    .replace(/^Input should be a valid boolean.*$/, "must be yes or no")
    .replace(/^List should have at least (\d+) items?.*$/, "needs at least $1")
    .replace(/^Input should be /, "must be ");
};

export const errorText = (err, fallback = "Something went wrong. Try again.") => {
  const d = err?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (d && !Array.isArray(d) && typeof d.message === "string") return d.message;  // { code, message } refusals
  if (Array.isArray(d)) {
    return d.map((x) => {
      const loc = (x.loc || []).filter((p) => p !== "body" && p !== "query");
      const key = loc.at(-1);
      const field = typeof key === "string" ? fieldLabel(key) : "";
      const atLeast = /^List should have at least (\d+) items?/.exec(x.msg || "");
      if (atLeast && typeof key === "string") {  // "Lines needs at least 1" -> "Add at least 1 line"
        const n = Number(atLeast[1]);
        const noun = fieldLabel(key).toLowerCase().replace(/ies$/, "y").replace(/s$/, "");
        return `Add at least ${n} ${noun}${n > 1 ? "s" : ""}`;
      }
      const msg = plainMessage(x.msg, typeof key === "string" && key.endsWith("_minor"));
      // name the row for list fields, e.g. ["body","minutes","action_items",1,"text"] -> "Action item 2, text"
      const i = loc.findIndex((p) => typeof p === "number");
      const row = i > 0 ? `${String(loc[i - 1]).replace(/_/g, " ").replace(/ies$/, "y").replace(/s$/, "")} ${loc[i] + 1}, ` : "";
      const name = `${row}${field}`.trim().replace(/,$/, "");
      if (!name) return msg.charAt(0).toUpperCase() + msg.slice(1);
      const sentence = /^(is|must|needs|can|isn't) /.test(msg);
      return `${name.charAt(0).toUpperCase()}${name.slice(1)}${sentence ? " " : ": "}${msg}`;
    }).join("; ");
  }
  if (!err?.response) return "Can't reach the server. Check your connection.";
  if (err.response.status >= 500) return "Something went wrong on the server. Try again, or tell support if it keeps happening.";
  return fallback;
};

/** Saves a blob (or text) as a file: the one anchor click behind every download. */
export function saveBlob(data, name, type = "text/csv;charset=utf-8") {
  const blob = data instanceof Blob ? data : new Blob([data], { type });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

/**
 * The one file download (P27, UI3-2): GETs `path` with the signed-in header (P25: no token in a URL), names the file
 * from Content-Disposition (else `fallbackName`), toasts a plain failure and returns the name, or null on failure.
 * `opts.error` replaces the failure text, `opts.forbidden` the 403 text, `opts.success` toasts "Downloaded <name>".
 */
export async function downloadBlob(path, params, fallbackName = "report.xlsx", opts = {}) {
  const { toast } = await import("sonner");
  try {
    const r = await api.get(path, { params, responseType: "blob" });
    const raw = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(r.headers?.["content-disposition"] || "")?.[1];
    let name = fallbackName;
    try { if (raw) name = decodeURIComponent(raw); } catch { name = raw; }
    saveBlob(r.data, name);
    if (opts.success) toast.success(`Downloaded ${name}`);
    return name;
  } catch (e) {
    toast.error(e?.response?.status === 403 ? (opts.forbidden || "You can't export this.") : (opts.error || "The export didn't download. Try again."));
    return null;
  }
}

/** A list export (`/export/<dataset>`), as CSV or Excel. */
export const downloadExport = (dataset, format = "csv") =>
  downloadBlob(`/export/${dataset}`, { format }, `${dataset}.${format}`, { forbidden: "You can't export this list." });

/** A stored file (photo, attachment) the browser opens directly, so the token rides in the query string. */
export const fileUrl = (id) => `${API}/files/${id}?token=${q()}`;

/** A photo or file on a feed post (checked against the post, so it works for files of any module). */
export const presencePhotoUrl = (userId) =>
  `${API}/activity/presence/photo/${userId}?token=${q()}`;

export const activityFileUrl = (postId, fileId) =>
  `${API}/activity/files/${postId}/${fileId}?token=${q()}`;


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
const PORTAL_PUBLIC = ["/portal/login", "/portal/request-access", "/portal/set-password", "/portal/forgot"];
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

/** A colleague's profile photo (versioned so the browser caches it until they change it). */
export const avatarUrl = (userId, version) =>
  `${API}/activity/avatars/${userId}?v=${version}&token=${q()}`;

/** A photo the API serves by path (profile photo or clock-in photo), with the token for <img>. */
export const photoUrl = (path) => `${API}${path}${path.includes("?") ? "&" : "?"}token=${q()}`;

/** A clock-in or clock-out photo on an attendance row, for HR and managers (P14B). */
export const attendancePhotoUrl = (attendanceId, which = "in") =>
  `${API}/hr/attendance/${attendanceId}/photo/${which}?token=${q()}`;
