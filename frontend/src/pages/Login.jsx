/**
 * Sign-in (P21 G): a quiet, cinematic page. The logo resolves out of a JB-blue glow over the aurora, then the glass form
 * rises in with the Specular "Sign in" button. With DEMO_LOGIN the one-click demo accounts sit beside it (below it on a
 * phone), grouped by department. A successful sign-in queues the welcome (components/arrival/Welcome.jsx).
 * Light and Off: everything is simply there (index.css "Arrival").
 */
import MicrosoftLogo from "@/components/ui/MicrosoftLogo";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { api, API, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { msErrorText, startMsBinding, takeMsVerifier } from "@/lib/msErrors";
import { groupByDepartment, queueWelcome } from "@/lib/arrival";
import { Alert, Input } from "@/components/ui";
import CodeSlots from "@/components/ui/motion/CodeSlots";
import AuroraBackdrop from "@/components/ui/motion/AuroraBackdrop";
import SpecularButton from "@/components/ui/motion/SpecularButton";

const safeNext = (n) => (n && n.startsWith("/") && !n.startsWith("//") && !n.startsWith("/\\") ? n : "/");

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
  const groups = useMemo(() => groupByDepartment(demo), [demo]);
  const [msOn, setMsOn] = useState(false); // P26D: Sign in with Microsoft, shown only when an admin switched it on
  const finishRef = useRef(null);

  useEffect(() => {
    api.get("/auth/demo-users").then((r) => setDemo(r.data.items)).catch(() => {});
    api.get("/auth/microsoft/config").then((r) => setMsOn(!!r.data.enabled)).catch(() => {});
  }, []);

  // coming back from Microsoft: /login#ms=<one-time code> (in the fragment, so no log or Referer sees it) trades for the
  // session only in the browser that started the sign-in; ?ms_error=<code> says why not (P27, SEC3-11)
  useEffect(() => {
    const why = params.get("ms_error");
    if (why) setError(msErrorText(why));
    const one = new URLSearchParams(window.location.hash.replace(/^#/, "")).get("ms");
    if (!one) return;
    window.history.replaceState(null, "", "/login");
    const verifier = takeMsVerifier();
    if (!verifier) { setError(msErrorText("expired")); return; }
    setBusy("microsoft");
    api.post("/auth/microsoft/exchange", { code: one, verifier })
      .then(async ({ data }) => {
        if (data.mfa_required) setMfaToken(data.mfa_token);
        else await finishRef.current(data);
      })
      .catch((err) => setError(errorText(err)))
      .finally(() => setBusy(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const startMicrosoft = async (e) => {
    e.preventDefault();
    try {
      const cv = await startMsBinding();
      window.location.href = `${API}/auth/microsoft/start?app=${encodeURIComponent(window.location.origin)}&cv=${cv}`;
    } catch { setError(msErrorText("failed")); }
  };

  // only a path inside this app: "//evil.example" or "https://..." would leave it (P24, SEC-C-7)
  const next = safeNext(params.get("next"));
  if (status === "ready") return <Navigate to={next} replace />;

  const finish = async (data) => {
    if (!data.mfa_setup_required) queueWelcome(data.user, data.timezone, next);
    await startSession(data.access_token);
    nav(data.mfa_setup_required ? "/mfa-setup" : next, { replace: true });
  };
  finishRef.current = finish;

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

  const showDemo = !mfaToken && demo.length > 0;

  return (
    <div className="board-glow relative min-h-screen overflow-x-clip px-4 pb-10 pt-[max(2.5rem,env(safe-area-inset-top))]" data-testid="login-page">
      <AuroraBackdrop />
      <div className={`relative mx-auto grid w-full max-w-md items-start gap-6 ${showDemo ? "lg:max-w-5xl lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)] lg:pt-[8vh]" : "sm:pt-[10vh]"}`}>
        <div>
          {/* the logo resolves out of the glow */}
          <div className="mb-6 flex flex-col items-center text-center">
            <div className="relative grid h-24 w-24 place-items-center">
              <span aria-hidden className="jb-arrival-glow jb-glow-in absolute -inset-8 rounded-full" />
              <img src="/jb-logo.png" alt="" className="jb-logo-resolve relative h-16 w-16 rounded-full" />
            </div>
            <p className="jb-logo-resolve mt-4 text-[17px] font-extrabold tracking-[0.18em]">JB ELITE ONE</p>
          </div>

          {/* then the glass form rises in */}
          <form onSubmit={submit} aria-label="Sign in" className="glass jb-rise-in relative w-full space-y-4 rounded-[28px] p-6 sm:p-8">
            <div>
              <h1 className="text-[22px] font-bold leading-tight">{mfaToken ? "One more step" : "Sign in"}</h1>
              <p className="mt-1 text-[14px] text-white/60">{mfaToken ? "Enter the 6-digit code from your authenticator app" : "Use your JB Elite work email to continue."}</p>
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
            <SpecularButton type="submit" disabled={!!busy} aria-busy={busy === true || undefined} className="w-full">
              {busy === true && <Loader2 size={17} aria-hidden className="animate-spin motion-reduce:animate-none" />}
              {mfaToken ? "Verify" : "Sign in"}
            </SpecularButton>
            {!mfaToken && msOn && (
              <a href={`${API}/auth/microsoft/start`} onClick={startMicrosoft} data-testid="ms-signin"
                 className="flex min-h-11 w-full items-center justify-center gap-2 rounded-xl bg-white/[0.06] text-[14px] font-semibold text-white transition hover:bg-white/10">
                <MicrosoftLogo />
                Sign in with Microsoft
              </a>
            )}
            {!mfaToken && <p className="text-center text-xs"><Link to="/forgot-password" className="text-white/60 hover:text-white hover:underline">Forgot your password?</Link></p>}
            {mfaToken && (
              <button type="button" onClick={() => { setMfaToken(null); setCode(""); }} className="w-full text-xs text-white/60 hover:text-white">
                Use a different account
              </button>
            )}
          </form>
        </div>

        {showDemo && (
          <section aria-labelledby="demo-title" className="glass jb-rise-in-late rounded-[28px] p-5 sm:p-6" data-testid="demo-accounts">
            <h2 id="demo-title" className="text-[15px] font-semibold">Demo sign-in</h2>
            <p className="mt-0.5 text-[13px] text-white/55">One tap signs in as that role. Synthetic data only.</p>
            <div className="mt-4 space-y-4">
              {groups.map(([dept, users]) => (
                <div key={dept} role="group" aria-label={dept}>
                  <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-white/55">{dept}</p>
                  <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 lg:grid-cols-2 xl:grid-cols-3">
                    {users.map((u) => (
                      <button key={u.id} type="button" disabled={!!busy} onClick={() => demoLogin(u)}
                              className="min-h-11 rounded-xl bg-white/[0.05] px-3 py-2 text-left transition hover:bg-jb/15 active:scale-[0.98] disabled:opacity-50">
                        <span className="block truncate text-[13px] font-semibold text-white">{u.role}</span>
                        <span className="block truncate text-[12px] text-white/55">{busy === u.id ? "Signing in…" : u.name}</span>
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
