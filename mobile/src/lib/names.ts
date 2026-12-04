// How the app greets people. "Paolo Garcia" -> "Paolo"; a name that starts with an initial ("J. Briones Jr.") is used
// in full, since "Hello, J." reads like a typo.
export function greetingName(name: string | null | undefined): string {
  const full = (name || "").trim().replace(/\s+/g, " ");
  if (!full) return "";
  const first = full.split(" ")[0];
  return /^[A-Za-z]\.?$/.test(first) ? full : first;
}
