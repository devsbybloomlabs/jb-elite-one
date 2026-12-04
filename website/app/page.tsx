import type { Metadata } from "next";
import Link from "next/link";
import { home } from "@/content/home";
import { SignalMotif } from "@/components/SignalMotif";
import { ImageSlot } from "@/components/ImageSlot";

export const metadata: Metadata = {
  title: "Semiconductor test handlers, equipment and service",
  description: home.hero.sub,
  alternates: { canonical: "/" },
};

export default function HomePage() {
  return (
    <>
      <section className="relative overflow-hidden bg-ink text-white">
        <div className="mx-auto grid max-w-[1440px] gap-10 px-4 pb-20 pt-14 md:grid-cols-12 md:gap-10 md:px-10 md:pb-32 md:pt-28">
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

      <section className="bg-mist" aria-labelledby="products-teaser">
        <div className="mx-auto grid max-w-[1440px] gap-12 px-4 py-20 md:grid-cols-2 md:items-center md:gap-16 md:px-10 md:py-32">
          <div>
            <h2 id="products-teaser" className="text-4xl font-bold tracking-display md:text-6xl">
              {home.productsTeaser.title}
            </h2>
            <p className="mt-6 max-w-lg text-lg text-muted">{home.productsTeaser.body}</p>
            <div className="mt-8 flex flex-wrap gap-x-8 gap-y-3 text-lg">
              <Link href="/products/test-handlers" className="link-text">Test handlers</Link>
              <Link href="/products/equipment" className="link-text">Test equipment</Link>
              <Link href="/products/spare-parts" className="link-text">Spare parts</Link>
            </div>
          </div>
          <ImageSlot label="PLACEHOLDER: product photograph (client to supply)" alt="PLACEHOLDER image slot: product photograph" />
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
