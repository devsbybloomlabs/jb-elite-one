/**
 * Magic Bento (after React Bits' MagicBento), for the Command Deck Simplified tiles and the number row on role first
 * screens (P21 A to C). A bento grid of cards; each card's edge glows where the pointer is (the shared Spotlight light)
 * and, on a desktop at Full, a few JB blue particles drift up inside the card under the pointer.
 *
 *   <MagicBento items={[{ label: "Bookings", key: "sales", title: "PHP 50.0M", description: "This month", span: 2 }]} />
 *   <MagicBento>{tiles.map((t) => <BentoCard key={t.id} ...>...</BentoCard>)}</MagicBento>
 *
 * Cards are plain sections (or links when `href` is set); the grid adds nothing for a screen reader to trip on. The
 * particles are a lazy chunk (MagicBentoParticles) mounted only while a card is hovered, never on touch.
 * React Bits' hugeicons are lucide's. Light and Off: the grid with no glow and no particles.
 */
import { lazy, Suspense, useState } from "react";
import { Link } from "react-router-dom";
import { useSpotlight } from "@/components/ui/motion/Spotlight";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const Particles = lazy(() => import("./MagicBentoParticles"));
const fine = () => typeof window !== "undefined" && !!window.matchMedia?.("(hover: hover) and (pointer: fine)").matches;

export function BentoCard({ label, title, description, icon: Icon, href, span = 1, particles = true, className, children, ...rest }) {
  const { level } = useEffects();
  const glow = level === "full";
  const spot = useSpotlight();
  const [hot, setHot] = useState(false);
  const Tag = href ? Link : "section";
  const enter = () => { if (glow && particles && fine()) setHot(true); };
  return (
    <Tag {...(href ? { to: href } : {})} {...rest} {...(glow ? spot : {})} onPointerEnter={enter}
         onPointerLeave={(e) => { setHot(false); if (glow) spot.onPointerLeave(e); }}
         data-bento="" className={cn("card relative flex min-h-[132px] flex-col justify-between gap-3 p-5", glow && "jb-spotlight", span === 2 && "sm:col-span-2", span === 3 && "sm:col-span-3", href && "transition-transform hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb", className)}>
      {hot && <Suspense fallback={null}><Particles /></Suspense>}
      {(label || Icon) && (
        <div className="relative flex items-center justify-between gap-2 text-[13px] font-semibold text-white/55">
          <span>{label}</span>{Icon && <Icon size={16} aria-hidden className="text-jb-soft" />}
        </div>
      )}
      {children ?? (
        <div className="relative">
          {title && <p className="text-[26px] font-bold leading-tight tracking-tight text-white">{title}</p>}
          {description && <p className="mt-1 text-[13px] text-white/55">{description}</p>}
        </div>
      )}
    </Tag>
  );
}

export default function MagicBento({ items, className, children, particles = true }) {
  return (
    <div data-magic-bento="" className={cn("grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4", className)}>
      {children ?? (items || []).map(({ key, ...it }, i) => <BentoCard key={key ?? i} particles={particles} {...it} />)}
    </div>
  );
}
