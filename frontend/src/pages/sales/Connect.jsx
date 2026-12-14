// BloomConnect's own page (/connect, the sidebar's Sales group; P26A first put it in the Deal Room tabs): the title, then
// the embed filling the screen. A contact's chat (/connect/chats/<id>) opens straight in it. The embed keeps its own skeleton, refused-frame message and "Open in new tab".
import { useLayoutEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Search } from "lucide-react";
import { useApi } from "@/lib/useApi";
import BloomEmbed from "@/components/bloom/BloomEmbed";
import { connectAppPath } from "@/components/bloom/connectPaths";
import { PageHeader } from "@/components/ui";
import BloomMark from "@/components/bloom/BloomMark";
import { NoAccess } from "@/components/layout/RouteNotice";
import { useAuth } from "@/lib/auth";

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
  // just the embed: a contact's chat (/connect/chats/<id>, from a deal or a customer) opens straight in it
  return (
    <div className="flex flex-col" data-testid="connect-page">
      <PageHeader info={{ label: "Bloom Connect" }} sub="Customer chats and contacts from your social media pages and web forms."
        title={<span className="inline-flex items-center gap-2.5"><BloomMark size={26} className="text-jb" />BloomConnect</span>} />
      <div ref={fillRef} style={fillStyle} className="[&>section]:h-full">
        <BloomEmbed product="connect" path={connectAppPath(section, id)} fill fallback={<ChatsFallback />} />
      </div>
    </div>
  );
}
