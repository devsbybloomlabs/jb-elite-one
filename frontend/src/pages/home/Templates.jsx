/**
 * Templates (P23, SOP JBE-ADM-008 step 4; Squadzip's template search and "Recently used templates"): every report form
 * in one place. Search, the ones used last, the ones meant for my role, then the rest. Picking one opens the composer
 * with it, where the required fields and photos are checked before posting.
 */
import { useMemo, useRef, useState } from "react";
import { Camera, ClipboardList, Search } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/useApi";
import { Link } from "react-router-dom";
import { Alert, Input, PageHeader } from "@/components/ui";
import Composer from "@/components/feed/Composer";
import PhoneComposer from "@/components/feed/PhoneComposer";
import { usePhone } from "@/components/feed/phone";
import { SkeletonRows } from "@/components/ui/Skeleton";

const fieldWords = (t) => t.fields.map((f) => f.label).join(", ");

function Card({ t, onPick }) {
  const photo = t.fields.find((f) => f.type === "photo");
  return (
    <li>
      <button type="button" onClick={() => onPick(t)} data-testid={`template-${t.key}`}
        className="flex h-full w-full flex-col gap-1 rounded-2xl bg-ink-800 p-4 text-left transition hover:bg-ink-700 active:scale-[0.99]">
        <span className="flex items-center gap-2 text-[16px] font-semibold text-white"><ClipboardList size={17} aria-hidden className="text-jb" /> {t.label}</span>
        <span className="text-[13px] text-jb-soft">#{t.tag}</span>
        <span className="line-clamp-2 text-[13.5px] text-white/60">{fieldWords(t)}</span>
        {photo && <span className="mt-1 inline-flex items-center gap-1 text-[12.5px] text-white/55"><Camera size={13} aria-hidden /> Needs {photo.min || 1} photo{(photo.min || 1) === 1 ? "" : "s"}</span>}
      </button>
    </li>
  );
}

function Group({ title, items, onPick }) {
  if (!items.length) return null;
  return (
    <section className="mb-6" aria-label={title}>
      <h2 className="mb-2 text-[15px] font-semibold text-white/80">{title}</h2>
      <ul className="grid gap-3 sm:grid-cols-2">{items.map((t) => <Card key={t.key} t={t} onPick={onPick} />)}</ul>
    </section>
  );
}

export default function Templates() {
  const { user } = useAuth();
  const phone = usePhone();
  const { data, loading, error } = useApi("/activity/templates");
  const [q, setQ] = useState("");
  const [preset, setPreset] = useState(null);
  const [phoneOpen, setPhoneOpen] = useState(false);
  const top = useRef(null);
  const items = useMemo(() => data?.items || [], [data]);
  const needle = q.trim().toLowerCase();
  const hit = (t) => !needle || [t.label, t.tag, fieldWords(t)].join(" ").toLowerCase().includes(needle);
  const recent = (data?.recent || []).map((k) => items.find((t) => t.key === k)).filter(Boolean).filter(hit);
  const seen = new Set(recent.map((t) => t.key));
  const mine = items.filter((t) => t.for_me && !seen.has(t.key) && hit(t));
  const rest = items.filter((t) => !t.for_me && !seen.has(t.key) && hit(t));
  const pick = (t) => {
    setPreset({ key: t.key, n: Date.now() });
    if (phone) setPhoneOpen(true);
    else top.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  return (
    <div className="mx-auto max-w-[860px] pb-16">
      <PageHeader title="Templates" info="templates" sub="Pick the template for what you did, fill in every required field and photo, then post."
        actions={<Link to="/templates/grid" className="inline-flex min-h-11 items-center text-[14px] font-semibold text-jb-soft hover:underline">Open as a table</Link>} />
      <div ref={top} className="scroll-mt-24">
        {!phone && preset && <div className="mb-6"><Composer user={user} presetTemplate={preset} onPosted={() => setPreset(null)} /></div>}
      </div>
      <div className="relative mb-5">
        <Search size={16} aria-hidden className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-white/50" />
        <Input aria-label="Search templates" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search templates" className="[&_input]:pl-9" />
      </div>
      {error && <Alert>{error}</Alert>}
      {loading && !data && <SkeletonRows rows={3} label="Loading templates" />}
      {data && !items.length && <p className="text-[14px] text-white/60">No templates yet. An administrator adds them in Control Room, Templates.</p>}
      <Group title="Recently used" items={recent} onPick={pick} />
      <Group title="For your role" items={mine} onPick={pick} />
      <Group title={mine.length || recent.length ? "Other templates" : "All templates"} items={rest} onPick={pick} />
      {needle && !recent.length && !mine.length && !rest.length && <p className="text-[14px] text-white/60">No template matches "{q}".</p>}
      {phone && <PhoneComposer open={phoneOpen} onClose={() => setPhoneOpen(false)} user={user} templates={items} initialTemplate={preset?.key || ""} />}
    </div>
  );
}
