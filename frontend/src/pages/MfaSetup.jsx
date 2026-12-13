import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, errorText, setToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Alert, Button } from "@/components/ui";
import CodeSlots from "@/components/ui/motion/CodeSlots";

/** Enrol a TOTP authenticator (PLT-08). Forced when the user's role requires MFA. */
export default function MfaSetup({ embedded = false }) {
  const { reload, user, status, logout } = useAuth();
  const nav = useNavigate();
  const [setup, setSetup] = useState(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // One secret per opening: every /auth/mfa/setup call replaces the pending secret, so a second call (React's dev
  // double effect, or the user loading after mount) left the page showing a secret the server no longer accepts.
  const asked = useRef(null);
  useEffect(() => {
    if (!user || user.mfa_enabled) return;
    if (!asked.current) asked.current = api.post("/auth/mfa/setup");
    let live = true;
    asked.current.then((r) => live && setSetup(r.data)).catch((e) => live && setError(errorText(e)));
    return () => { live = false; };
  }, [user]);

  const enable = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post("/auth/mfa/enable", { code });
      setToken(data.access_token);
      await reload();
      if (!embedded) nav("/", { replace: true });
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  if (user?.mfa_enabled) return <Alert kind="info">Multi-factor sign-in is on for your account.</Alert>;

  const body = (
    <form onSubmit={enable} className="space-y-4">
      {status === "mfa_setup" && <Alert kind="info">Your role requires multi-factor sign-in. Set it up to continue.</Alert>}
      <ol className="list-decimal space-y-1 pl-5 text-sm text-white/70">
        <li>Open Microsoft Authenticator, Google Authenticator or 1Password.</li>
        <li>Scan this code, or enter the key by hand.</li>
        <li>Type the 6-digit code it shows.</li>
      </ol>
      {setup && (
        <div className="flex flex-col items-center gap-3">
          {/* white behind the QR so any scanner reads it; rendered as an image so the SVG can never run script */}
          <img alt="Authenticator QR code" className="h-44 w-44 rounded-xl bg-[#fff] p-2" src={setup.qr_data_uri} />
          <code className="break-all rounded-lg bg-ink-900 px-3 py-2 text-xs text-white/70">{setup.secret}</code>
        </div>
      )}
      <CodeSlots label="Code" required value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
      <Alert>{error}</Alert>
      <Button type="submit" busy={busy} disabled={!setup} className="w-full">Turn on</Button>
      {!embedded && <button type="button" onClick={logout} className="w-full text-xs text-white/50 hover:text-white">Sign out</button>}
    </form>
  );

  if (embedded) return body;
  return (
    <div className="board-glow grid min-h-screen place-items-center px-4">
      <div className="card w-full max-w-sm p-6 sm:p-8">
        <h1 className="mb-4 text-lg font-bold">Set up multi-factor sign-in</h1>
        {body}
      </div>
    </div>
  );
}
