// CSX-01/02 portal sign-in, access request and invite (set password) pages.
import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { errorText, portalApi } from "@/lib/api";
import { Alert, Button, Input } from "@/components/ui";
import { usePortal } from "@/pages/portal/ui";

function Frame({ title, sub, children }) {
  return (
    <div className="board-glow grid min-h-screen place-items-center bg-ink-900 px-4 py-10 text-white">
      <main className="card w-full max-w-md p-6 sm:p-8">
        <div className="mb-5 flex items-center gap-3">
          <img src="/jb-logo.png" alt="" className="h-10 w-10 rounded-full" />
          <div>
            <p className="text-[15px] font-extrabold tracking-wide">JB ELITE <span className="text-jb">CUSTOMER PORTAL</span></p>
            <p className="text-xs text-white/65">For approved JB Elite customers</p>
          </div>
        </div>
        <h1 className="text-xl font-bold">{title}</h1>
        {sub && <p className="mt-1 text-sm text-white/70">{sub}</p>}
        <div className="mt-5">{children}</div>
      </main>
    </div>
  );
}

const safeNext = (n) => (n && n.startsWith("/portal") && !n.startsWith("//") ? n : "/portal");

export function PortalLogin() {
  const { me, startSession } = usePortal();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState([]);

  useEffect(() => { portalApi.get("/demo-users").then((r) => setDemo(r.data.items)).catch(() => {}); }, []);
  if (me) return <Navigate to={safeNext(params.get("next"))} replace />;

  const finish = (data) => { startSession(data); nav(safeNext(params.get("next")), { replace: true }); };
  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      finish((await portalApi.post("/login", { email, password })).data);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  const demoLogin = async (u) => {
    setError("");
    setBusy(u.email);
    try {
      finish((await portalApi.post("/demo-login", { email: u.email })).data);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Frame title="Sign in" sub="Use your company email address.">
      <form onSubmit={submit} className="space-y-4">
        <Input label="Company email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Input label="Password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        <Alert>{error}</Alert>
        <Button type="submit" busy={busy === true} disabled={!!busy} className="w-full py-2.5">Sign in</Button>
      </form>
      <p className="mt-3 text-sm"><Link to="/portal/forgot" className="text-white/65 underline-offset-2 hover:text-white hover:underline">Forgot your password?</Link></p>
      <p className="mt-3 text-sm text-white/70">
        New here? <Link to="/portal/request-access" className="font-semibold text-jb-soft underline-offset-2 hover:underline">Request access</Link>
      </p>
      {demo.length > 0 && (
        <div className="mt-5 border-t border-white/[0.08] pt-4">
          <p className="mb-2 text-xs font-medium text-white/65">Demo sign-in · synthetic data</p>
          <div className="grid grid-cols-2 gap-1.5">
            {demo.map((u) => (
              <button key={u.email} type="button" disabled={!!busy} onClick={() => demoLogin(u)}
                      className="rounded-xl bg-white/[0.05] px-3 py-2 text-left transition hover:bg-jb/20 disabled:opacity-50">
                <span className="block truncate text-xs font-semibold text-white">{u.role_label}</span>
                <span className="block truncate text-[11px] text-white/65">{busy === u.email ? "Signing in…" : u.name}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </Frame>
  );
}

/** P24 (FLOW-7): a single-use set-password link by email; the answer never says whether the address has an account. */
export function PortalForgot() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try { setSent((await portalApi.post("/forgot", { email })).data.message); } catch (err) { setError(errorText(err)); } finally { setBusy(false); }
  };
  return (
    <Frame title={sent ? "Check your email" : "Forgot your password?"} sub={sent || "Enter your company email and we'll send a link to choose a new one."}>
      {!sent && (
        <form onSubmit={submit} className="space-y-4">
          <Input label="Company email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <Alert>{error}</Alert>
          <Button type="submit" busy={busy} className="w-full py-2.5">Send the link</Button>
        </form>
      )}
      <p className="mt-5 text-sm"><Link to="/portal/login" className="font-semibold text-jb-soft hover:underline">Back to sign in</Link></p>
    </Frame>
  );
}

/** P24 (FLOW-7): a signed-in customer user changes their own password. */
export function PortalPassword() {
  const { startSession } = usePortal();
  const [f, setF] = useState({ current_password: "", new_password: "", repeat: "" });
  const [msg, setMsg] = useState({});
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    if (f.new_password !== f.repeat) { setMsg({ err: "The two passwords don't match" }); return; }
    setBusy(true);
    setMsg({});
    try {
      startSession((await portalApi.post("/me/password", { current_password: f.current_password, new_password: f.new_password })).data);
      setF({ current_password: "", new_password: "", repeat: "" });
      setMsg({ ok: "Password changed. Your other devices were signed out." });
    } catch (err) { setMsg({ err: errorText(err) }); } finally { setBusy(false); }
  };
  return (
    <div className="mx-auto max-w-md rounded-2xl bg-ink-800 p-6">
      <h1 className="text-xl font-bold text-white">Change your password</h1>
      <form onSubmit={submit} className="mt-4 space-y-4">
        <Input label="Current password" type="password" autoComplete="current-password" required value={f.current_password} onChange={(e) => setF({ ...f, current_password: e.target.value })} />
        <Input label="New password" type="password" autoComplete="new-password" required minLength={10} hint="At least 10 characters" value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.target.value })} />
        <Input label="Repeat new password" type="password" autoComplete="new-password" required minLength={10} value={f.repeat} onChange={(e) => setF({ ...f, repeat: e.target.value })} />
        <Alert>{msg.err}</Alert>
        <Alert kind="info">{msg.ok}</Alert>
        <Button type="submit" busy={busy} className="w-full py-2.5">Change password</Button>
      </form>
    </div>
  );
}

export function RequestAccess() {
  const [f, setF] = useState({ email: "", name: "", title: "" });
  const [done, setDone] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      setDone((await portalApi.post("/request-access", f)).data.message);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  if (done) {
    return (
      <Frame title="Request received">
        <p role="status" className="text-sm text-white/85">{done}</p>
        <p className="mt-5 text-sm"><Link to="/portal/login" className="font-semibold text-jb-soft hover:underline">Back to sign in</Link></p>
      </Frame>
    );
  }
  return (
    <Frame title="Request access" sub="Access is given by company email domain. Your company's portal admin or JB Elite approves each request.">
      <form onSubmit={submit} className="space-y-4">
        <Input label="Company email" type="email" autoComplete="email" required value={f.email} onChange={set("email")} />
        <Input label="Full name" autoComplete="name" required minLength={2} value={f.name} onChange={set("name")} />
        <Input label="Job title" autoComplete="organization-title" value={f.title} onChange={set("title")} hint="Helps your admin pick the right access" />
        <Alert>{error}</Alert>
        <Button type="submit" busy={busy} className="w-full py-2.5">Send request</Button>
      </form>
      <p className="mt-5 text-sm text-white/70">
        Already have access? <Link to="/portal/login" className="font-semibold text-jb-soft hover:underline">Sign in</Link>
      </p>
    </Frame>
  );
}

export function SetPassword() {
  const { startSession } = usePortal();
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const nav = useNavigate();
  const [invite, setInvite] = useState(null);
  const [bad, setBad] = useState("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) { setBad("This link is missing its code. Open the link from your invite email again."); return; }
    portalApi.post("/invite/check", { token }).then((r) => setInvite(r.data)).catch((e) => setBad(errorText(e)));
  }, [token]);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (pw !== pw2) { setError("The two passwords don't match"); return; }
    setBusy(true);
    try {
      startSession((await portalApi.post("/set-password", { token, password: pw })).data);
      nav("/portal", { replace: true });
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  if (bad) {
    return (
      <Frame title="Link not valid">
        <Alert>{bad}</Alert>
        <p className="mt-4 text-sm text-white/75">Ask your company's portal admin or your JB Elite account manager to send a new invite.</p>
        <p className="mt-5 text-sm"><Link to="/portal/login" className="font-semibold text-jb-soft hover:underline">Go to sign in</Link></p>
      </Frame>
    );
  }
  if (!invite) return <Frame title="Checking your link…" />;
  return (
    <Frame title="Set your password" sub={`${invite.name || invite.email}, welcome to the ${invite.customer_name} portal.`}>
      <form onSubmit={submit} className="space-y-4">
        <Input label="Email" value={invite.email} readOnly autoComplete="username" />
        <Input label="New password" type="password" autoComplete="new-password" required minLength={10} value={pw}
               onChange={(e) => setPw(e.target.value)} hint="At least 10 characters" />
        <Input label="Repeat password" type="password" autoComplete="new-password" required minLength={10} value={pw2}
               onChange={(e) => setPw2(e.target.value)} />
        <Alert>{error}</Alert>
        <Button type="submit" busy={busy} className="w-full py-2.5">Set password and sign in</Button>
      </form>
    </Frame>
  );
}
