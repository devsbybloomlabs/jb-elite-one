// Thin fetch wrapper: bearer token, JSON or multipart, readable errors. Writes that must survive a dropped
// connection go through the outbox (lib/outbox.ts), which adds an Idempotency-Key.
import { API } from "./config";

let token: string | null = null;
let onUnauthorized: (() => void) | null = null;

export const setToken = (t: string | null) => { token = t; };
export const getToken = () => token;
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

export type RequestOpts = { method?: string; json?: unknown; form?: Multipart; headers?: Record<string, string>; timeoutMs?: number };

export async function request<T = any>(path: string, opts: RequestOpts = {}): Promise<{ data: T; status: number; replay: boolean }> {
  const headers: Record<string, string> = { Accept: "application/json", ...(opts.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (opts.form) body = await toFormData(opts.form);
  else if (opts.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.json); }
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), opts.timeoutMs ?? 30000);
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, { method: opts.method || (body ? "POST" : "GET"), headers, body, signal: ctrl.signal });
  } catch (e) {
    throw new NetworkError(e instanceof Error ? e.message : "Network error");
  } finally {
    clearTimeout(timer);
  }
  const text = await res.text();
  let data: any = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (res.status === 401 && token && onUnauthorized) onUnauthorized();
  if (!res.ok) throw new ApiError(res.status, errorText(data?.detail, `Request failed (${res.status})`), data?.detail);
  return { data, status: res.status, replay: res.headers.get("Idempotent-Replay") === "true" };
}

export const get = async <T = any>(path: string) => (await request<T>(path)).data;
