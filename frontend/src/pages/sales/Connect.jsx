// P26A: Bloom Connect as a page of the Deal Room. Chats, Contacts, Deals and Tasks are sub-paths of /sales/connect; the
// Connect app fills the rest of the screen. The embed keeps its own skeleton, refused-frame message and "Open in new tab".
import { useLayoutEffect, useRef, useState } from "react";
import { NavLink, Navigate, useParams } from "react-router-dom";
import BloomEmbed from "@/components/bloom/BloomEmbed";
import { CONNECT_SECTIONS, connectAppPath, connectRoute } from "@/components/bloom/connectPaths";
import TabRow from "@/components/ui/motion/TabRow";
import InfoTip from "@/components/ui/InfoTip";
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

export default function Connect() {
  const { can } = useAuth();
  const { section, id } = useParams();
  const [fillRef, fillStyle] = useFillHeight();
  if (!can("sales") && !can("marketing")) return <NoAccess />;
  if (!section) return <Navigate to={connectRoute("chats")} replace />;
  if (!CONNECT_SECTIONS.some((s) => s.key === section)) return <Navigate to={connectRoute("chats")} replace />;
  return (
    <div className="flex flex-col" data-testid="connect-page">
      {/* one header only: the Deal Room tabs above, these section tabs, then the embed's own bar (title and "Powered by") */}
      <h1 className="sr-only">Bloom Connect</h1>
      <div className="flex items-start gap-2">
        <TabRow aria-label="Connect sections" className="m-0 mb-3 min-w-0 p-0">
          {CONNECT_SECTIONS.map((s) => (
            <NavLink key={s.key} to={connectRoute(s.key)} aria-current={s.key === section ? "page" : undefined}
                     className={() => tabClass(s.key === section)}>{s.label}</NavLink>
          ))}
        </TabRow>
        <InfoTip label="Bloom Connect" size={14} className="mt-2.5" />
      </div>
      <div ref={fillRef} style={fillStyle} className="[&>section]:h-full">
        <BloomEmbed product="connect" path={connectAppPath(section, id)} label={CONNECT_SECTIONS.find((s) => s.key === section).label.toLowerCase()} fill />
      </div>
    </div>
  );
}
