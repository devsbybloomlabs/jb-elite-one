// Thin fetch wrapper: bearer token, JSON or multipart, readable errors. Writes that must survive a dropped
// connection go through the outbox (lib/outbox.ts), which adds an Idempotency-Key.
import { API } from "./config";

let token: string | null = null;
let onUnauthorized: (() => void) | null = null;

export const setToken = (t: string | null) => {
  token = t;
  media = null;
  if (t) refreshMediaToken().catch(() => {});
};
export const getToken = () => token;

// P24 (SEC-B-10): image URLs carry a 30-minute media token that only opens photos and files, never the access token.
let media: { token: string; until: number } | null = null;
let renewing: Promise<string> | null = null;
export function refreshMediaToken(): Promise<string> {
  if (!token) return Promise.resolve("");
  renewing = renewing || request<{ token: string; expires_in: number }>("/auth/media-token", { method: "POST" })
    .then(({ data }) => { media = { token: data.token, until: Date.now() + (data.expires_in - 120) * 1000 }; return data.token; })
    .finally(() => { renewing = null; });
  return renewing;
}
/** The current media token; renews it in the background when it is close to running out. */
export const getMediaToken = () => {
  if (!media || media.until - Date.now() < 5 * 60 * 1000) refreshMediaToken().catch(() => {});
  return media && media.until > Date.now() ? media.token : "";
};
export const setUnauthorizedHandler = (fn: (() => void) | null) => { onUnauthorized = fn; };

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) { super(message); }
}
/** Thrown when the request never reached the server (offline, DNS, timeout). */
export class NetworkError extends Error {}

export type FilePart = { uri: string; name: string; type: string };
export type Multipart = Record<string, string | number | boolean | FilePart | null | undefined>;

export function errorText(detail: unknown, fallback = "Something went wrong"): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const first = detail[0] as { loc?: unknown[]; msg?: string } | undefined;
    if (first?.msg) {
      const field = (first.loc || []).filter((x) => x !== "body").join(" ");
      return field ? `${field}: ${first.msg}` : first.msg;
    }
  }
  return fallback;
}

const isFile = (v: unknown): v is FilePart => !!v && typeof v === "object" && "uri" in (v as object);

async function toFormData(parts: Multipart): Promise<FormData> {
  const fd = new FormData();
  for (const [k, v] of Object.entries(parts)) {
    if (v === null || v === undefined) continue;
    if (isFile(v)) {
      if (typeof document !== "undefined") {
        // web: turn the blob/data URI into a real Blob
        const blob = await (await fetch(v.uri)).blob();
        fd.append(k, new File([blob], v.name, { type: v.type }));
      } else {
        // React Native's FormData takes {uri, name, type}
        fd.append(k, v as unknown as Blob);
      }
    } else {
      fd.append(k, String(v));
    }
  }
  return fd;
}

export type RequestOpts = {
  method?: string; json?: unknown; form?: Multipart; headers?: Record<string, string>; timeoutMs?: number;
  /** Background calls: a 401 is just an error here and does not end the session in the app. */
  quiet401?: boolean;
};

/** What a screen shows when the server could not be reached at all (instead of the browser's "Failed to fetch"). */
export const NO_CONNECTION = "Couldn't reach JB Elite. Check your connection and try again.";

export async function request<T = any>(path: string, opts: RequestOpts = {}): Promise<{ data: T; status: number; replay: boolean }> {
  const headers: Record<string, string> = { Accept: "application/json", ...(opts.headers || {}) };
  if (token && !headers.Authorization) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (opts.form) body = await toFormData(opts.form);
  else if (opts.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.json); }
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), opts.timeoutMs ?? 30000);
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, { method: opts.method || (body ? "POST" : "GET"), headers, body, signal: ctrl.signal });
  } catch {
    throw new NetworkError(NO_CONNECTION);
  } finally {
    clearTimeout(timer);
  }
  const text = await res.text();
  let data: any = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (res.status === 401 && token && onUnauthorized && !opts.quiet401) onUnauthorized();
  if (!res.ok) throw new ApiError(res.status, errorText(data?.detail, `Request failed (${res.status})`), data?.detail);
  return { data, status: res.status, replay: res.headers.get("Idempotent-Replay") === "true" };
}

export const get = async <T = any>(path: string) => (await request<T>(path)).data;
