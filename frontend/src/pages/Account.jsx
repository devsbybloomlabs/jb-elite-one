import { useState } from "react";
import { api, errorText, setToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { roleLabel } from "@/lib/format";
import MfaSetup from "@/pages/MfaSetup";
import { Alert, Button, Input, PageHeader } from "@/components/ui";

export default function Account() {
  const { user } = useAuth();
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [msg, setMsg] = useState({});
  const change = async (e) => {
    e.preventDefault();
    try {
      const { data } = await api.post("/auth/password", pw);
      setToken(data.access_token);
      setPw({ current_password: "", new_password: "" });
      setMsg({ ok: "Password changed. Other sessions were signed out." });
    } catch (err) {
      setMsg({ err: errorText(err) });
    }
  };
  return (
    <>
      <PageHeader title="Account and security" sub={`${user?.email} · ${user?.role_ids?.map(roleLabel).join(", ")}`} />
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card p-5">
          <h2 className="mb-4 font-semibold">Multi-factor sign-in</h2>
          <MfaSetup embedded />
        </div>
        <form onSubmit={change} className="card space-y-3 p-5">
          <h2 className="font-semibold">Change password</h2>
          <Input label="Current password" type="password" autoComplete="current-password" required value={pw.current_password}
                 onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
          <Input label="New password" type="password" autoComplete="new-password" minLength={10} required hint="At least 10 characters"
                 value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
          <Alert>{msg.err}</Alert>
          <Alert kind="info">{msg.ok}</Alert>
          <Button type="submit">Change password</Button>
        </form>
      </div>
    </>
  );
}
