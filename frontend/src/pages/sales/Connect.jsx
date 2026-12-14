// BloomConnect's own page (/connect, the sidebar's Sales group; P26A first put it in the Deal Room tabs). Chats and
// Contacts are sub-paths; the Connect app fills the rest of the screen. The embed keeps its own skeleton, refused-frame message and "Open in new tab".
import { useLayoutEffect, useRef, useState } from "react";
import { Link, NavLink, Navigate, useParams } from "react-router-dom";
import { Search } from "lucide-react";
import { useApi } from "@/lib/useApi";
import BloomEmbed from "@/components/bloom/BloomEmbed";
import { CONNECT_SECTIONS, connectAppPath, connectRoute } from "@/components/bloom/connectPaths";
import TabRow from "@/components/ui/motion/TabRow";
import { PageHeader } from "@/components/ui";
import BloomMark from "@/components/bloom/BloomMark";
import { NoAccess } from "@/components/layout/RouteNotice";
import { useAuth } from "@/lib/auth";
import { tabClass } from "@/lib/tabs";

/** The embed fills the screen under the tabs: its top is measured, so a change to the bars above needs no new number here. */
function useFillHeight() {
  const ref = useRef(null);
  const [top, setTop] = useState(240);
  useLayoutEffect(() => {
    const measure = () => { if (ref.current) setTop(Math.round(ref.current.getBoundingClientRect().top + window.scrollY)); };
    measure();
    window.addEventListener("resize", measure);
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(measure) : null;
    if (ro && ref.current?.parentElement) ro.observe(ref.current.parentElement);
    return () => { window.removeEventListener("resize", measure); ro?.disconnect(); };
  }, []);
  return [ref, { height: `max(420px, calc(100dvh - ${top}px - var(--bottom-bar-h) - 1.5rem))` }];
}

/** FLOW3-6: when the embed cannot load, a rep can still chat from the customer's own Chats tab (their page, with JB's context). */
function ChatsFallback() {
  const [q, setQ] = useState("");
  const { data } = useApi(q.trim().length >= 2 ? "/customers" : null, { q: q.trim(), limit: 6 });
  return (
    <div className="mt-5 border-t border-white/[0.06] pt-4 text-left">
      <p className="text-sm font-semibold">Chat with a customer from their page</p>
      <p className="mt-1 text-xs text-white/55">Open the customer and use its Chats tab: the same conversations, inside JB Elite.</p>
      <label className="relative mt-3 block">
        <span className="sr-only">Find a customer</span>
        <Search size={14} aria-hidden className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-white/40" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a customer" data-testid="connect-fallback-search"
               className="w-full rounded-xl border border-white/10 bg-panel py-2 pl-8 pr-3 text-sm text-white outline-none focus:border-jb" />
      </label>
      <ul className="mt-2 grid gap-1">
        {(data?.items || []).map((c) => (
          <li key={c.code}><Link to={`/sales/customers/${c.code}`} className="block rounded-lg px-2 py-1.5 text-sm text-jb-soft hover:bg-white/[0.06]">{c.name}<span className="ml-2 text-xs text-white/45">{c.code}</span></Link></li>
        ))}
      </ul>
    </div>
  );
}

export default function Connect() {
  const { can } = useAuth();
  const { section, id } = useParams();
  const [fillRef, fillStyle] = useFillHeight();
  if (!can("sales") && !can("marketing")) return <NoAccess />;
  if (!section) return <Navigate to={connectRoute("chats")} replace />;
  if (!CONNECT_SECTIONS.some((s) => s.key === section)) return <Navigate to={connectRoute("chats")} replace />;
  return (
    <div className="flex flex-col" data-testid="connect-page">
      <PageHeader info={{ label: "Bloom Connect" }} sub="Customer chats and contacts from WhatsApp and web forms."
        title={<span className="inline-flex items-center gap-2.5"><BloomMark size={26} className="text-jb" />BloomConnect</span>} />
      <div className="flex items-start gap-2">
        <TabRow aria-label="BloomConnect sections" className="m-0 mb-3 min-w-0 p-0">
          {CONNECT_SECTIONS.map((s) => (
            <NavLink key={s.key} to={connectRoute(s.key)} aria-current={s.key === section ? "page" : undefined}
                     className={() => tabClass(s.key === section)}>{s.label}</NavLink>
          ))}
        </TabRow>
      </div>
      <p className="-mt-1 mb-2 text-xs text-white/50">Deals live in the Pipeline and tasks in The Desk; BloomConnect here is for chats and contacts.</p>
      <div ref={fillRef} style={fillStyle} className="[&>section]:h-full">
        <BloomEmbed product="connect" path={connectAppPath(section, id)} label={CONNECT_SECTIONS.find((s) => s.key === section).label.toLowerCase()} fill fallback={<ChatsFallback />} />
      </div>
    </div>
  );
}
