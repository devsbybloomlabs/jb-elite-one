/**
 * "Confirm it's you" (P22): a passkey or the password, checked just before an action that must be the account holder's
 * own (clocking in and out, adding a passkey). `confirmItsYou({ purpose, title, reason })` opens the one sheet
 * (`<StepUpHost />`, mounted once in AppShell) and resolves to:
 *   - a step-up token to send as the `X-Step-Up` header (`stepUpHeaders`),
 *   - "" when there is no connection and the person chose to go on anyway (a clock then saves offline, flagged for HR),
 *   - null when they cancelled.
 * The passkey button is offered when the account has a passkey and the browser supports them; the options are fetched
 * as the sheet opens so the tap goes straight to Face ID, fingerprint or Windows Hello.
 */
import { createElement, useCallback, useEffect, useState } from "react";
import { Fingerprint, KeyRound, WifiOff } from "lucide-react";
import { browserSupportsWebAuthn, startAuthentication } from "@simplewebauthn/browser";
import { api, errorText } from "@/lib/api";
import { isNetworkError } from "@/lib/offline";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { Button, Input } from "@/components/ui";

const EVENT = "jb:stepup";
let pending = null;  // { resolve } of the open request

/** Ask the person to confirm it's them. One request at a time; a second call while one is open waits for it. */
export function confirmItsYou(opts = {}) {
  return new Promise((resolve) => {
    const prev = pending;
    if (prev) prev.resolve(null);
    pending = { resolve };
    window.dispatchEvent(new CustomEvent(EVENT, { detail: { purpose: "clock", ...opts } }));
  });
}

export const stepUpHeaders = (token) => (token ? { "X-Step-Up": token } : {});

/** A refusal that means "confirm it's you (again)": none was sent, or it expired or was used. */
export function isReauthError(e) {
  const s = e?.response?.status;
  const c = e?.response?.data?.detail?.code;
  return (s === 428 && c === "reauth_required") || (s === 403 && c === "reauth_expired");
}

export const passkeysSupported = () => {
  try { return browserSupportsWebAuthn() && window.isSecureContext; } catch { return false; }
};

/** A passkey step-up from options already fetched (so the tap reaches the authenticator without waiting). */
async function passkeyToken(prepared) {
  const credential = await startAuthentication({ optionsJSON: prepared.options });
  const r = await api.post("/auth/step-up/passkey", { challenge_id: prepared.challenge_id, credential });
  return r.data.token;
}

function plainPasskeyError(e) {
  const n = e?.name;
  if (n === "NotAllowedError" || n === "AbortError") return "The passkey check was cancelled or timed out. Try again or use your password.";
  if (n === "InvalidStateError") return "This device has no passkey for your account. Use your password.";
  return errorText(e, "The passkey check did not go through. Use your password.");
}

export function StepUpHost() {
  const [req, setReq] = useState(null);  // { purpose, title, reason, passkeys, offlineLabel }
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(null);  // "password" | "passkey"
  const [err, setErr] = useState(null);
  const [offline, setOffline] = useState(false);
  const [prepared, setPrepared] = useState(null);  // passkey options for this opening
  const focusField = () => document.getElementById("stepup-password")?.focus();

  useEffect(() => {
    const on = (e) => {
      setReq(e.detail); setPassword(""); setErr(null); setBusy(null); setPrepared(null);
      setOffline(!navigator.onLine);
    };
    window.addEventListener(EVENT, on);
    return () => window.removeEventListener(EVENT, on);
  }, []);

  const canPasskey = !!req && (req.passkeys ?? 1) > 0 && passkeysSupported() && !offline;
  useEffect(() => {  // fetch the passkey options as the sheet opens
    if (!req || !canPasskey) return undefined;
    let live = true;
    api.post("/auth/step-up/passkey/options", { purpose: req.purpose })
      .then((r) => live && setPrepared(r.data))
      .catch((e) => { if (live && isNetworkError(e)) setOffline(true); if (live) setPrepared(false); });
    return () => { live = false; };
  }, [req, canPasskey]);

  const finish = useCallback((value) => {
    const p = pending;
    pending = null;
    setReq(null);
    p?.resolve(value);
  }, []);

  const withPassword = async (e) => {
    e?.preventDefault();
    if (!password || busy) return;
    setBusy("password"); setErr(null);
    try {
      const r = await api.post("/auth/step-up", { purpose: req.purpose, password });
      finish(r.data.token);
    } catch (x) {
      if (isNetworkError(x)) setOffline(true);
      else { setErr(errorText(x)); setPassword(""); focusField(); }
    } finally {
      setBusy(null);
    }
  };

  const withPasskey = async () => {
    if (!prepared || busy) return;
    setBusy("passkey"); setErr(null);
    try {
      finish(await passkeyToken(prepared));
    } catch (x) {
      if (isNetworkError(x)) setOffline(true);
      else setErr(plainPasskeyError(x));
      setPrepared(null);  // a challenge is single use: fetch a fresh one for the next try
      api.post("/auth/step-up/passkey/options", { purpose: req.purpose }).then((r) => setPrepared(r.data)).catch(() => setPrepared(false));
    } finally {
      setBusy(null);
    }
  };

  const open = !!req;
  const title = req?.title || "Confirm it's you";
  return createElement(AdaptiveSheet, {
    open, onOpenChange: (o) => { if (!o) finish(null); }, title,
    description: req?.reason || "Use your passkey or enter your password.",
  },
    createElement("div", { className: "grid gap-4", "data-testid": "stepup-sheet" },
      offline && createElement("div", { role: "status", className: "flex gap-3 rounded-2xl bg-amber-400/10 p-3 text-[14px] text-amber-200", "data-testid": "stepup-offline" },
        createElement(WifiOff, { size: 18, "aria-hidden": true, className: "mt-0.5 shrink-0" }),
        createElement("div", null,
          createElement("p", { className: "font-semibold" }, "No connection"),
          createElement("p", { className: "mt-0.5 text-amber-100/80" }, req?.offlineLabel
            || "Your passkey or password can't be checked right now. You can still go on: it saves with this time and HR checks it."),
          req?.offlineLabel !== false && createElement(Button, { variant: "ghost", className: "mt-2", onClick: () => finish(""), "data-testid": "stepup-go-offline" }, "Go on without checking"))),
      canPasskey && prepared !== false && createElement(Button, {
        onClick: withPasskey, busy: busy === "passkey", disabled: !prepared || !!busy, "data-testid": "stepup-passkey",
        className: "h-12 w-full rounded-full text-[16px]",
      }, createElement(Fingerprint, { size: 18, "aria-hidden": true }), " Use passkey"),
      canPasskey && prepared !== false && createElement("p", { className: "text-center text-[13px] text-white/50" }, "or use your password"),
      createElement("form", { onSubmit: withPassword, className: "grid gap-3" },
        createElement(Input, {
          id: "stepup-password", label: "Password", type: "password", autoComplete: "current-password", value: password,
          autoFocus: !canPasskey, onChange: (e) => setPassword(e.target.value), "data-testid": "stepup-password",
        }),
        err && createElement("p", { role: "alert", className: "text-[14px] text-red-300", "data-testid": "stepup-error" }, err),
        createElement(Button, {
          type: "submit", variant: canPasskey && prepared !== false ? "ghost" : "primary", busy: busy === "password",
          disabled: !password || !!busy, "data-testid": "stepup-confirm", className: "h-12 w-full rounded-full text-[16px]",
        }, createElement(KeyRound, { size: 17, "aria-hidden": true }), " Confirm with password"))));
}
