// P26A: Bloom Connect as a page of the Deal Room. Chats, Contacts, Deals and Tasks are sub-paths of /sales/connect; the
// Connect app fills the rest of the screen. The embed keeps its own skeleton, refused-frame message and "Open in new tab".
import { NavLink, Navigate, useParams } from "react-router-dom";
import BloomEmbed from "@/components/bloom/BloomEmbed";
import { CONNECT_SECTIONS, connectAppPath, connectRoute } from "@/components/bloom/connectPaths";
import TabRow from "@/components/ui/motion/TabRow";
import { PageHeader } from "@/components/ui";
import { NoAccess } from "@/components/layout/RouteNotice";
import { useAuth } from "@/lib/auth";
import { tabClass } from "@/lib/tabs";

export default function Connect() {
  const { can } = useAuth();
  const { section, id } = useParams();
  if (!can("sales") && !can("marketing")) return <NoAccess />;
  if (!section) return <Navigate to={connectRoute("chats")} replace />;
  if (!CONNECT_SECTIONS.some((s) => s.key === section)) return <Navigate to={connectRoute("chats")} replace />;
  const tabs = (
    <TabRow aria-label="Connect sections" className="m-0 max-w-full p-0">
      {CONNECT_SECTIONS.map((s) => (
        <NavLink key={s.key} to={connectRoute(s.key)} aria-current={s.key === section ? "page" : undefined}
                 className={() => tabClass(s.key === section)}>{s.label}</NavLink>
      ))}
    </TabRow>
  );
  return (
    <div className="flex flex-col" data-testid="connect-page">
      <PageHeader title="Bloom Connect" actions={tabs} />
      {/* the viewport minus the top bar, tabs and header; the bottom bar on phones */}
      <div className="-mt-2 h-[calc(100dvh-var(--bottom-bar-h)-19rem)] min-h-[420px] lg:h-[calc(100dvh-15.5rem)] [&>section]:h-full">
        <BloomEmbed product="connect" path={connectAppPath(section, id)} label={CONNECT_SECTIONS.find((s) => s.key === section).label.toLowerCase()} fill />
      </div>
    </div>
  );
}
