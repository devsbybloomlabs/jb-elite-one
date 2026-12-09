/**
 * "Who's in today" (P11.1, Squadzip reference): the people in my department, who is online and who is clocked in.
 * HR and managers also see the clock-in time, GPS accuracy and photo, the same audience as the clock-in itself.
 */
import { useState } from "react";
import { presencePhotoUrl } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { PresenceCtx, STATE_LABEL, usePresenceLive } from "@/lib/presence";
import { Avatar } from "@/components/feed/StoryCard";
import PlaceButton from "@/components/PlaceButton";
import InfoTip from "@/components/ui/InfoTip";
import AvatarStack from "@/components/ui/motion/AvatarStack";

const SHOWN = 8;
const hhmm = (iso) => (iso ? new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(iso)) : "");

export default function WhosIn({ department, refreshKey }) {
  const { data, reload } = useApi("/activity/presence", { department, refreshKey });
  usePresenceLive(reload);  // someone came online or clocked in: update at once (P18A)
  const [all, setAll] = useState(false);
  if (!data?.items?.length) return null;
  const items = all ? data.items : data.items.slice(0, SHOWN);
  const map = Object.fromEntries(data.items.map((p) => [p.id, p]));
  return (
    <PresenceCtx.Provider value={map}>
      <section data-tour="whos-in" aria-label="Who's in today" className="min-w-0 rounded-[20px] bg-ink-800 p-5">
        <h2 className="flex items-center gap-1.5 text-[17px] font-semibold text-white">
          Who&apos;s in today <InfoTip label="Who's in today" />
        </h2>
        <p className="mt-0.5 text-[13px] text-white/55">{data.counts.clocked_in} of {data.counts.people} clocked in · {data.counts.online} online</p>
        {/* the faces of who is clocked in right now; hover or focus one for the name (Animated Tooltip) */}
        <div className="mt-3"><AvatarStack label="Clocked in now" max={7}
          people={data.items.filter((p) => p.time_in && !p.time_out).map((p) => ({ id: p.id, name: p.name, sub: `In at ${hhmm(p.time_in)}` }))} /></div>
        <ul className="mt-3 grid gap-1">
          {items.map((p) => (
            <li key={p.id} className="flex items-center gap-3 py-1.5">
              <Avatar name={p.name} size={36} userId={p.id} />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[15px] text-white">{p.name}</span>
                <span className="block text-[13px] text-white/55">
                  {STATE_LABEL[p.state]}
                  {p.time_in ? ` · in at ${hhmm(p.time_in)}` : ""}
                  {p.time_out ? ` · out at ${hhmm(p.time_out)}` : ""}
                </span>
                {p.geo && <PlaceButton geo={p.geo} who={p.name} when={`Clocked in ${hhmm(p.time_in)}`} title="Where they clocked in"
                  photoUrl={p.photo ? presencePhotoUrl(p.id) : null} />}
              </span>
            </li>
          ))}
        </ul>
        {data.items.length > SHOWN && (
          <button type="button" onClick={() => setAll((a) => !a)} className="mt-2 text-[14px] font-semibold text-white/65 hover:text-white">
            {all ? "Show less" : `Show all ${data.items.length}`}
          </button>
        )}
      </section>
    </PresenceCtx.Provider>
  );
}
