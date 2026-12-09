import { useEffect, useState } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input } from "@/components/ui";
import CodeSlots from "@/components/ui/motion/CodeSlots";
import AuroraBackdrop from "@/components/ui/motion/AuroraBackdrop";

export default function Login() {
  const { status, startSession } = useAuth();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaToken, setMfaToken] = useState(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState([]);

  useEffect(() => {
    api.get("/auth/demo-users").then((r) => setDemo(r.data.items)).catch(() => {});
  }, []);

  if (status === "ready") return <Navigate to={params.get("next") || "/"} replace />;

  const finish = async (data) => {
    await startSession(data.access_token);
    nav(data.mfa_setup_required ? "/mfa-setup" : params.get("next") || "/", { replace: true });
  };

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (!mfaToken) {
        const { data } = await api.post("/auth/login", { email, password });
        if (data.mfa_required) setMfaToken(data.mfa_token);
        else await finish(data);
      } else {
        const { data } = await api.post("/auth/mfa/verify", { mfa_token: mfaToken, code });
        await finish(data);
      }
    } catch (err) {
      setError(errorText(err));
      if (err.response?.data?.detail?.startsWith?.("Sign-in expired")) { setMfaToken(null); setCode(""); }
    } finally {
      setBusy(false);
    }
  };

  const demoLogin = async (u) => {
    setError("");
    setBusy(u.id);
    try {
      await finish((await api.post("/auth/demo-login", { user_id: u.id })).data);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="board-glow relative grid min-h-screen place-items-center px-4 py-10">
      <AuroraBackdrop />
      <form onSubmit={submit} className="card relative w-full max-w-md space-y-4 p-6 sm:p-8">
        <div className="mb-2 flex items-center gap-3">
          <img src="/jb-logo.png" alt="" className="h-10 w-10 rounded-full" />
          <div>
            <p className="text-[15px] font-extrabold tracking-wide">JB ELITE ONE</p>
            <p className="text-xs text-white/45">{mfaToken ? "Enter the 6-digit code from your authenticator app" : "Sign in to continue"}</p>
          </div>
        </div>
        {!mfaToken ? (
          <>
            <Input label="Work email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
            <Input label="Password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </>
        ) : (
          <CodeSlots label="Authentication code" required autoFocus value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
        )}
        <Alert>{error}</Alert>
        <Button type="submit" busy={busy === true} disabled={!!busy} className="w-full py-2.5">{mfaToken ? "Verify" : "Sign in"}</Button>
        {mfaToken && (
          <button type="button" onClick={() => { setMfaToken(null); setCode(""); }} className="w-full text-xs text-white/50 hover:text-white">
            Use a different account
          </button>
        )}
        {!mfaToken && demo.length > 0 && (
          <div className="border-t border-white/[0.06] pt-4">
            <p className="mb-2 text-xs font-medium text-white/50">Demo sign-in · synthetic data</p>
            <div className="grid grid-cols-2 gap-1.5">
              {demo.map((u) => (
                <button key={u.id} type="button" disabled={!!busy} onClick={() => demoLogin(u)}
                        className="rounded-xl bg-white/[0.04] px-3 py-2 text-left transition hover:bg-jb/15 active:scale-[0.98] disabled:opacity-50">
                  <span className="block truncate text-xs font-semibold text-white">{u.role}</span>
                  <span className="block truncate text-[11px] text-white/45">{busy === u.id ? "Signing in…" : u.name}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </form>
    </div>
  );
}
