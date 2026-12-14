/**
 * Bloom Connect and Bloom Engage, opened from the Sales module (P17A; they used to sit at the bottom of the sidebar).
 * The Deal Room header has two buttons: Bloom Connect goes to its own page (/connect; no sidebar entry, AppShell
 * forwards the old `#connect=` links, and old `?bloom=connect` links go to the page), and Bloom Engage opens the
 * BloomEmbed in a modal. `?bloom=engage` opens the Engage modal and tidies the address.
 */
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import * as Dialog from "@radix-ui/react-dialog";
import { Megaphone, X } from "lucide-react";
import BloomEmbed from "@/components/bloom/BloomEmbed";
import BloomMark from "@/components/bloom/BloomMark";
import { connectRoute } from "@/components/bloom/connectPaths";
import { api } from "@/lib/api";
import { ScrollLock } from "@/lib/scrollLock";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui";

export default function BloomLaunchers() {
  const { can } = useAuth();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const [engage, setEngage] = useState(false);
  const [poweredBy, setPoweredBy] = useState();
  const showConnect = can("marketing") || can("sales");
  const showEngage = can("marketing");

  useEffect(() => {
    const want = params.get("bloom");
    if (!want) return;
    if (want === "connect" && showConnect) { nav(connectRoute("chats"), { replace: true }); return; }
    if (want === "engage" && showEngage) setEngage(true);
    const next = new URLSearchParams(params);
    next.delete("bloom");
    setParams(next, { replace: true });
  }, [params, setParams, showConnect, showEngage, nav]);

  useEffect(() => {
    if (!engage || poweredBy) return;
    api.get("/meta/branding").then((r) => r.data?.powered_by && setPoweredBy(r.data.powered_by)).catch(() => {});
  }, [engage, poweredBy]);

  if (!showEngage && !showConnect) return null;
  return (
    <>
      {showConnect && <Button variant="ghost" data-testid="bloom-connect-open" title="Bloom Connect: customer chats and contacts" onClick={() => nav(connectRoute("chats"))}><BloomMark size={15} /> Bloom Connect</Button>}
      {showEngage && <Button variant="ghost" data-testid="bloom-engage-open" title="Bloom Engage: outbound campaigns" onClick={() => setEngage(true)}><Megaphone size={15} /> Bloom Engage</Button>}
      <Dialog.Root open={engage} onOpenChange={setEngage}>
        <Dialog.Portal>
          <ScrollLock />
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/70 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
          <Dialog.Content aria-describedby={undefined}
            className="fixed inset-0 z-50 flex flex-col bg-ink-950 outline-none data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 md:inset-[5vh_5vw] md:overflow-hidden md:rounded-3xl md:ring-1 md:ring-white/10">
            <Dialog.Title className="sr-only">Bloom Engage</Dialog.Title>
            <div className="flex min-h-0 flex-1 flex-col pt-[env(safe-area-inset-top)]">
              <div className="flex shrink-0 items-center justify-between px-3 pt-1">
                <span className="pl-2 text-sm font-semibold text-white/60">JB Elite / <b className="text-white">Bloom Engage</b></span>
                <Dialog.Close aria-label="Close" className="grid h-11 w-11 place-items-center rounded-full text-white/80 active:bg-white/10"><X size={20} /></Dialog.Close>
              </div>
              <BloomEmbed product="engage" label="campaigns" poweredBy={poweredBy} fill className="min-h-0 flex-1 !rounded-none border-0" />
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
