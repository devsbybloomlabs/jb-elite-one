/**
 * Why a Sign in with Microsoft round trip came back without a session. The server sends a short code in `?ms_error=`,
 * never text, so a crafted link cannot make the page show wording of someone else's choosing (P27, SEC3-11b). The
 * browser keeps the secret a sign-in is bound to (`jb_ms_verifier`, sessionStorage) so only the browser that started it can finish it.
 */
export const MS_ERRORS = {
  expired: "That sign-in link expired. Start again.",
  cancelled: "Microsoft sign-in was cancelled.",
  no_email: "Microsoft did not share an email for this account.",
  no_account: "No JB Elite One account matches that Microsoft email. Ask an admin to add you.",
  link_first: "Link Microsoft first: sign in with your password, then open Account > Settings > Linked Microsoft account.",
  signin_first: "Sign in to JB Elite One first, then link Microsoft.",
  email_mismatch: "That Microsoft account does not have the same email as your JB Elite One account.",
  already_linked: "That Microsoft account is already linked to someone else.",
  disabled: "This account is turned off. Ask an admin.",
  guest: "Guest accounts cannot sign in this way.",
  locked: "Too many attempts. Wait a few minutes and try again.",
  failed: "Microsoft sign-in did not work. Try again.",
};

export const msErrorText = (code) => (code ? MS_ERRORS[code] || MS_ERRORS.failed : "");

const KEY = "jb_ms_verifier";

const hex = (buf) => Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("");

/** Make and keep a fresh secret for one sign-in; returns its SHA-256 (hex), which the server binds the sign-in to. */
export async function startMsBinding() {
  const secret = hex(crypto.getRandomValues(new Uint8Array(32)));
  sessionStorage.setItem(KEY, secret);
  return hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(secret)));
}

/** The secret kept by startMsBinding (used once), or "" when this browser did not start the sign-in. */
export function takeMsVerifier() {
  const v = sessionStorage.getItem(KEY) || "";
  sessionStorage.removeItem(KEY);
  return v;
}
