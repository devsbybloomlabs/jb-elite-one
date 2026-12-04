import type { Metadata } from "next";
import Link from "next/link";
import { servicesPage } from "@/content/services";
import { PageHero } from "@/components/PageHero";
import { ImageSlot } from "@/components/ImageSlot";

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
    </>
  );
}
