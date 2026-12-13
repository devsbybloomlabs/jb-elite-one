/**
 * The JB Elite One personal tab inside Microsoft Teams (P26D). Teams loads /teams-tab; we ask the Teams client for the
 * person's single sign-on token (Teams JS getAuthToken), trade it at /auth/microsoft/teams for a normal session, and
 * open the app. If the person is not linked yet, or has a second step on, they are told where to finish that once.
 * Outside Teams the page just points to the normal sign-in. `?mock_email=` plays Teams on a mock-mode demo server.
 */
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { queueWelcome } from "@/lib/arrival";
import AuroraBackdrop from "@/components/ui/motion/AuroraBackdrop";

// P27 (UI3-13): the Teams JS library is served from this site (public/vendor, a copy of Microsoft's 2.31.1 build) and pinned
// with an integrity hash, so no third-party CDN can change what runs in the tab. Updating it means a new file and a new hash.
const TEAMS_JS = "/vendor/MicrosoftTeams-2.31.1.min.js";
const TEAMS_JS_SRI = "sha384-ihAqYgEJz9hzEU+HaYodG1aTzjebC/wKXQi1nWKZG7OLAUyOL9ZrzD/SfZu79Jeu";
class LoadError extends Error {}

const loadTeamsJs = () => new Promise((resolve, reject) => {
  if (window.microsoftTeams) return resolve(window.microsoftTeams);
  const s = document.createElement("script");
  s.src = TEAMS_JS;
  s.integrity = TEAMS_JS_SRI;
  s.crossOrigin = "anonymous";
  s.integrity = TEAMS_JS_SRI;
  s.crossOrigin = "anonymous";
  s.onload = () => resolve(window.microsoftTeams);
  s.onerror = () => reject(new LoadError("Could not load Teams"));
  document.head.appendChild(s);
});

export default function TeamsTab() {
  const { status, startSession } = useAuth();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const [state, setState] = useState({ kind: "working" });
  const ran = useRef(false);

  useEffect(() => {
    if (ran.current || status === "ready") return;
    ran.current = true;
    (async () => {
      try {
        // the mock sign-in is a development aid: production builds never read it (and the server refuses it off a demo server)
        let token = process.env.NODE_ENV !== "production" && params.get("mock_email") ? `mock:${params.get("mock_email")}` : null;
        if (!token) {
          const teams = await loadTeamsJs().catch((e) => { throw e instanceof LoadError ? e : new LoadError("Could not load Teams"); });
          await teams.app.initialize();
          token = await teams.authentication.getAuthToken();
        }
        const { data } = await api.post("/auth/microsoft/teams", { token });
        if (data.mfa_required) return setState({ kind: "mfa" });
        queueWelcome(data.user, data.timezone, "/");
        await startSession(data.access_token);
        nav("/", { replace: true });
      } catch (err) {
        const code = err?.response?.status;
        if (err instanceof LoadError) return setState({ kind: "load" });
        setState({ kind: code === 401 ? "unlinked" : "outside", message: code === 401 ? errorText(err) : "" });
      }
    })();
  }, [status, params, startSession, nav]);

  if (status === "ready") return <Navigate to="/" replace />;
  const msg = {
    working: "Signing you in with Microsoft...",
    mfa: "Your account asks for a code. Open JB Elite One in your browser once to sign in, then come back to Teams.",
    unlinked: state.message || "Your Microsoft account is not linked to JB Elite One yet.",
    outside: "This page is meant to open inside Microsoft Teams.",
    load: "Could not load Teams. Check your connection and try again.",
  }[state.kind];
  return (
    <div className="board-glow relative grid min-h-screen place-items-center px-4" data-testid="teams-tab">
      <AuroraBackdrop />
      <div className="glass relative w-full max-w-sm space-y-4 rounded-[28px] p-8 text-center">
        <img src="/jb-logo.png" alt="" className="mx-auto h-14 w-14 rounded-full" />
        <p className="text-[17px] font-extrabold tracking-[0.18em]">JB ELITE ONE</p>
        <p className="flex items-center justify-center gap-2 text-[14px] text-white/70" role="status">
          {state.kind === "working" && <Loader2 size={16} aria-hidden className="animate-spin motion-reduce:animate-none" />}
          {msg}
        </p>
        {state.kind === "load" && <button type="button" onClick={() => window.location.reload()} className="hit-44 inline-block text-sm font-semibold text-jb-soft hover:underline">Try again</button>}
        {state.kind !== "working" && <Link to="/login" target="_top" className="inline-block text-sm font-semibold text-jb-soft hover:underline">Open the normal sign-in</Link>}
      </div>
    </div>
  );
}
