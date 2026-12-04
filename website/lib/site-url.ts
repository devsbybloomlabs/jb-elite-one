// Base URLs come from NEXT_PUBLIC_* env vars at build time (see README.md).
export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3012").replace(/\/$/, "");
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8011").replace(/\/$/, "");
export const PORTAL_URL = process.env.NEXT_PUBLIC_PORTAL_URL || "http://localhost:3011/portal/login";
