import type { Metadata } from "next";
import Link from "next/link";
import { home } from "@/content/home";
import { SignalMotif } from "@/components/SignalMotif";
import { ImageSlot } from "@/components/ImageSlot";
import { productCategories } from "@/content/products";
import { HeroBeams } from "@/components/motion/HeroBeams";
import { CardsCarousel } from "@/components/motion/CardsCarousel";
import { InfiniteMovingCards } from "@/components/motion/InfiniteMovingCards";

export const metadata: Metadata = {
  title: "Semiconductor test handlers, equipment and service",
  description: home.hero.sub,
  alternates: { canonical: "/" },
};

// Every product, one card each, in the order of the product lines.
const productCards = productCategories.flatMap((c) =>
  c.items.map((it) => ({ href: `/products/${c.slug}`, category: c.navLabel, title: it.name, summary: it.summary })),
);

export default function HomePage() {
  return (
    <>
      <section className="relative overflow-hidden bg-ink text-white">
        <HeroBeams />
        <div className="relative mx-auto grid max-w-[1440px] gap-10 px-4 pb-20 pt-14 md:grid-cols-12 md:gap-10 md:px-10 md:pb-32 md:pt-28">
          <div className="reveal md:col-span-7">
            <h1 className="text-[2.7rem] font-bold leading-[0.93] tracking-display md:text-[6rem]">{home.hero.headline}</h1>
            <p className="mt-6 max-w-xl text-lg text-white/90 md:text-xl">{home.hero.sub}</p>
            <div className="mt-9 flex flex-col gap-3 sm:flex-row">
              <Link href={home.hero.primaryCta.href} className="btn-primary">
                {home.hero.primaryCta.label}
              </Link>
              <Link href={home.hero.secondaryCta.href} className="btn-secondary">
                {home.hero.secondaryCta.label}
              </Link>
            </div>
          </div>
          <div className="md:col-span-5 md:self-end">
            <div className="h-40 md:h-64">
              <SignalMotif />
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-[1440px] px-4 py-20 md:px-10 md:py-32" aria-labelledby="pillars-heading">
        <h2 id="pillars-heading" className="sr-only">
          Why JB Elite
        </h2>
        <ul className="grid gap-12 md:grid-cols-3 md:gap-10">
          {home.pillars.map((p) => (
            <li key={p.title} className="border-t-4 border-jb pt-6">
              <h3 className="text-2xl font-bold tracking-display">{p.title}</h3>
              <p className="mt-3 text-lg text-muted">{p.body}</p>
            </li>
          ))}
        </ul>
      </section>

      <section className="overflow-hidden bg-mist" aria-labelledby="products-teaser">
        <div className="mx-auto max-w-[1440px] px-4 py-20 md:px-10 md:py-32">
          <div className="grid gap-6 md:grid-cols-2 md:items-end md:gap-16">
            <h2 id="products-teaser" className="text-4xl font-bold tracking-display md:text-6xl">
              {home.productsTeaser.title}
            </h2>
            <div>
              <p className="max-w-lg text-lg text-muted">{home.productsTeaser.body}</p>
              <Link href="/products" className="link-text mt-4 inline-block text-lg">
                All product lines
              </Link>
            </div>
          </div>
          <div className="mt-12">
            <CardsCarousel cards={productCards} label="Product range" />
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-[1440px] px-4 py-20 md:px-10 md:py-32" aria-labelledby="services-teaser">
        <div className="grid gap-12 md:grid-cols-2 md:gap-16">
          <ImageSlot label="PLACEHOLDER: service photograph (client to supply)" alt="PLACEHOLDER image slot: service photograph" />
          <div className="md:self-center">
            <h2 id="services-teaser" className="text-4xl font-bold tracking-display md:text-6xl">
              {home.servicesTeaser.title}
            </h2>
            <p className="mt-6 max-w-lg text-lg text-muted">{home.servicesTeaser.body}</p>
            <Link href="/services" className="link-text mt-8 inline-block text-lg">
              See all services
            </Link>
          </div>
        </div>
      </section>

      <section className="overflow-hidden bg-ink py-20 text-white md:py-28" aria-labelledby="quotes-heading">
        <div className="mx-auto max-w-[1440px] px-4 md:px-10">
          <h2 id="quotes-heading" className="mb-10 text-4xl font-bold tracking-display md:text-6xl">
            {home.testimonials.title}
          </h2>
          <InfiniteMovingCards items={home.testimonials.items} label="Customer quotes" />
        </div>
      </section>

      <section className="bg-jb text-ink" aria-labelledby="closing-heading">
        <div className="mx-auto flex max-w-[1440px] flex-col gap-8 px-4 py-20 md:flex-row md:items-end md:justify-between md:px-10 md:py-28">
          <div className="max-w-2xl">
            <h2 id="closing-heading" className="text-4xl font-bold tracking-display md:text-6xl">
              {home.closing.title}
            </h2>
            <p className="mt-5 text-lg">{home.closing.body}</p>
          </div>
          <Link href={home.closing.cta.href} className="inline-flex min-h-12 items-center justify-center bg-ink px-6 py-3 text-base font-semibold text-white hover:bg-white hover:text-ink">
            {home.closing.cta.label}
          </Link>
        </div>
      </section>
    </>
  );
}
