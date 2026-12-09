/**
 * "My day": the profile and clock panel (MePanel), reachable from anywhere on a phone: the bottom bar's Menu card, the
 * account sheet, and the Home composer. It is mounted once in the app shell and opened with openMyDay(); it loads
 * today's itinerary itself when it opens.
 */
import { useEffect, useState } from "react";
import MePanel from "@/components/attendance/MePanel";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";

export const openMyDay = () => window.dispatchEvent(new Event("jb:open-myday"));

export default function MyDayHost() {
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  const live = useApi(open ? "/activity/home" : null);
  useEffect(() => {
    const on = () => setOpen(true);
    window.addEventListener("jb:open-myday", on);
    return () => window.removeEventListener("jb:open-myday", on);
  }, []);
  return <MePanel open={open} onOpenChange={setOpen} home={live.data} reload={live.reload} canDone={can("comms", "edit")} />;
}
