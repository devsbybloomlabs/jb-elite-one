import type { Metadata } from "next";
import { contactPage } from "@/content/contact";
import { site } from "@/content/site";
import { PageHero } from "@/components/PageHero";
import { ContactTabs } from "@/components/ContactTabs";

export const metadata: Metadata = {
  title: "Contact and request a quote",
  description: contactPage.intro,
  alternates: { canonical: "/contact" },
};

export default function ContactPage() {
  return (
    <>
      <PageHero title={contactPage.title} />
      <section className="mx-auto grid max-w-[1440px] gap-14 px-4 py-14 md:grid-cols-12 md:gap-10 md:px-10 md:py-20" aria-label="Contact form">
        <div className="md:col-span-7">
          <ContactTabs />
        </div>
        <aside className="md:col-span-4 md:col-start-9 text-lg" aria-label="Contact details">
          <h2 className="text-2xl font-bold tracking-display">Reach us directly</h2>
          {/* PLACEHOLDER: details below come from content/site.ts until the client batch (WEB-03). */}
          <p className="mt-4">{site.address.line1}, {site.address.line2}, {site.address.country}</p>
          <p className="mt-4">
            <a href={`mailto:${site.email}`} className="link-text">{site.email}</a>
          </p>
          <p className="mt-2">
            <a href={`tel:${site.phone.replace(/\s/g, "")}`} className="link-text">{site.phone}</a>
          </p>
          <p className="mt-4 text-muted">{site.hours}</p>
        </aside>
      </section>
    </>
  );
}
