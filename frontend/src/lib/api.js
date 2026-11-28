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

export const api = axios.create({ baseURL: API });

api.interceptors.request.use((config) => {
  const t = getToken();
  if (t) config.headers.Authorization = `Bearer ${t}`;
  return config;
});

api.interceptors.response.use(
  (r) => r,
  (err) => {
    const status = err.response?.status;
    const onAuthPage = window.location.pathname.startsWith("/login");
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
  if (Array.isArray(d)) return d.map((x) => x.msg).join(", ");
  if (!err?.response) return "Can't reach the server. Check your connection.";
  return fallback;
};

/** Opens an export download in a new tab (the token rides in the query string only for /export). */
export const exportUrl = (dataset, format = "csv") =>
  `${API}/export/${dataset}?format=${format}&token=${encodeURIComponent(getToken() || "")}`;

export const fetchDashboard = async () => (await api.get("/dashboard")).data;
