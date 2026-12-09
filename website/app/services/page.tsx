import type { Metadata } from "next";
import Link from "next/link";
import { servicesPage } from "@/content/services";
import { PageHero } from "@/components/PageHero";
import { ImageSlot } from "@/components/ImageSlot";
import { CompareSlider } from "@/components/motion/CompareSlider";
import { CleanTrace, NoisyTrace } from "@/components/SignalTraces";

export const metadata: Metadata = {
  title: "Services",
  description: servicesPage.intro,
  alternates: { canonical: "/services" },
};

export default function ServicesPage() {
  return (
    <>
      <PageHero title={servicesPage.title} intro={servicesPage.intro} />
      <section className="mx-auto grid max-w-[1440px] gap-12 px-4 py-16 md:grid-cols-12 md:gap-10 md:px-10 md:py-24" aria-labelledby="service-list">
        <h2 id="service-list" className="sr-only">Service list</h2>
        <ul className="divide-y divide-mist md:col-span-7">
          {servicesPage.items.map((s) => (
            <li key={s.name} className="py-7">
              <h3 className="text-2xl font-semibold">{s.name}</h3>
              <p className="mt-2 text-lg text-muted">{s.summary}</p>
            </li>
          ))}
        </ul>
        <div className="md:col-span-4 md:col-start-9">
          <ImageSlot label="PLACEHOLDER: service photograph (client to supply)" alt={servicesPage.imageAlt} ratio="3/4" />
          <Link href="/contact" className="btn-primary mt-8 w-full">Talk to us about service</Link>
        </div>
      </section>
      <section className="bg-mist" aria-labelledby="compare-heading">
        <div className="mx-auto grid max-w-[1440px] gap-10 px-4 py-16 md:grid-cols-12 md:gap-10 md:px-10 md:py-24">
          <div className="md:col-span-4">
            <h2 id="compare-heading" className="text-4xl font-bold tracking-display md:text-5xl">{servicesPage.compare.title}</h2>
            <p className="mt-5 text-lg text-muted">{servicesPage.compare.body}</p>
          </div>
          <figure className="m-0 md:col-span-8">
            <CompareSlider
              before={<NoisyTrace />}
              after={<CleanTrace />}
              beforeLabel={servicesPage.compare.beforeLabel}
              afterLabel={servicesPage.compare.afterLabel}
              label="Compare the signal before and after service"
            />
            <figcaption className="mt-3 text-sm text-muted">{servicesPage.compare.caption}</figcaption>
          </figure>
        </div>
      </section>
    </>
  );
}
