import { site } from "@/content/site";
import { SITE_URL } from "@/lib/site-url";

// PLACEHOLDER: organisation data below is placeholder until the client confirms it (WEB-03).
export function OrganizationJsonLd() {
  const data = {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: site.name,
    ...(site.contactConfirmed ? { legalName: site.legalName } : {}),
    url: SITE_URL,
    logo: `${SITE_URL}/jb-logo.png`,
    ...(site.contactConfirmed ? { description: site.description } : {}),
    // Contact details, address and served regions are PLACEHOLDER until JB Elite confirms them (WEB-03); search
    // engines must not index invented facts, so they are published only once `site.contactConfirmed` is true.
    ...(site.contactConfirmed
      ? {
          email: site.email,
          telephone: site.phone,
          address: {
            "@type": "PostalAddress",
            streetAddress: site.address.line1,
            addressLocality: site.address.line2,
            addressCountry: site.address.country,
          },
          areaServed: site.entities.map((e) => e.name),
        }
      : {}),
  };
  return (
    <script
      type="application/ld+json"
      // Static, build-time data only; "<" is escaped so the payload cannot close the script tag.
      dangerouslySetInnerHTML={{ __html: JSON.stringify(data).replace(/</g, "\\u003c") }}
    />
  );
}
