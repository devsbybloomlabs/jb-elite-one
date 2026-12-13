/**
 * P24 (FLOW-7): forgot password for staff. /forgot-password asks for the work email (the answer never says whether the
 * account exists); the email's link opens /reset-password?token=..., which sets a new password once and signs out every
 * device. Same glass look as the sign-in page.
 */
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, errorText } from "@/lib/api";
import { Alert, Input } from "@/components/ui";
import AuroraBackdrop from "@/components/ui/motion/AuroraBackdrop";
import SpecularButton from "@/components/ui/motion/SpecularButton";

function Shell({ title, sub, children }) {
  return (
    <div className="board-glow relative min-h-screen overflow-x-clip px-4 pb-10 pt-[max(2.5rem,env(safe-area-inset-top))]">
      <AuroraBackdrop />
      <div className="relative mx-auto w-full max-w-md sm:pt-[10vh]">
        <div className="mb-6 flex flex-col items-center text-center">
          <img src="/jb-logo.png" alt="" className="h-16 w-16 rounded-full" />
          <p className="mt-4 text-[17px] font-extrabold tracking-[0.18em]">JB ELITE ONE</p>
        </div>
        <div className="glass relative w-full space-y-4 rounded-[28px] p-6 sm:p-8">
          <div>
            <h1 className="text-[22px] font-bold leading-tight">{title}</h1>
            {sub && <p className="mt-1 text-[14px] text-white/60">{sub}</p>}
          </div>
          {children}
        </div>
      </div>
    </div>
  );
}

const back = <p className="text-center text-sm"><Link to="/login" className="font-semibold text-jb-soft hover:underline">Back to sign in</Link></p>;

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try { setSent((await api.post("/auth/forgot", { email })).data.message); } catch (err) { setError(errorText(err)); } finally { setBusy(false); }
  };
  if (sent) {
    return (
      <Shell title="Check your email" sub={sent}>
        <p className="text-sm text-white/65">The link works once and for an hour. No email after a few minutes? Check spam, or ask an admin in Control Room to reset your password.</p>
        {back}
      </Shell>
    );
  }
  return (
    <Shell title="Forgot your password?" sub="Enter your work email and we'll send a link to choose a new one.">
      <form onSubmit={submit} className="space-y-4" data-testid="forgot-form">
        <Input label="Work email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Alert>{error}</Alert>
        <SpecularButton type="submit" disabled={busy} aria-busy={busy || undefined} className="w-full">Send the link</SpecularButton>
      </form>
      {back}
    </Shell>
  );
}

export function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const nav = useNavigate();
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (pw !== pw2) { setError("The two passwords don't match"); return; }
    setBusy(true);
    try { await api.post("/auth/reset", { token, new_password: pw }); setDone(true); } catch (err) { setError(errorText(err)); } finally { setBusy(false); }
  };
  if (!token) {
    return <Shell title="Link not valid" sub="This link is missing its code. Open the link from the email again, or ask for a new one.">
      <p className="text-center text-sm"><Link to="/forgot-password" className="font-semibold text-jb-soft hover:underline">Ask for a new link</Link></p>
    </Shell>;
  }
  if (done) {
    return (
      <Shell title="Password changed" sub="Every device that was signed in has been signed out. Sign in with your new password.">
        <SpecularButton type="button" onClick={() => nav("/login", { replace: true })} className="w-full">Sign in</SpecularButton>
      </Shell>
    );
  }
  return (
    <Shell title="Choose a new password" sub="At least 10 characters. Every signed-in device will be signed out.">
      <form onSubmit={submit} className="space-y-4" data-testid="reset-form">
        <Input label="New password" type="password" autoComplete="new-password" required minLength={10} value={pw} onChange={(e) => setPw(e.target.value)} hint="At least 10 characters" />
        <Input label="Repeat password" type="password" autoComplete="new-password" required minLength={10} value={pw2} onChange={(e) => setPw2(e.target.value)} />
        <Alert>{error}</Alert>
        <SpecularButton type="submit" disabled={busy} aria-busy={busy || undefined} className="w-full">Change password</SpecularButton>
      </form>
      {error && <p className="text-center text-sm"><Link to="/forgot-password" className="font-semibold text-jb-soft hover:underline">Ask for a new link</Link></p>}
    </Shell>
  );
}
