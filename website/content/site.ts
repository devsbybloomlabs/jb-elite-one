// PLACEHOLDER: all site-wide copy and contact facts below are placeholders until the client batch arrives (WEB-03).
// Replace values in this file only; no component code needs to change.

export const site = {
  // PLACEHOLDER: confirm legal trading name and how it appears on the site.
  name: "JB Elite",
  legalName: "JB Elite (placeholder legal name)",
  // PLACEHOLDER: one-line positioning statement.
  tagline: "Semiconductor test equipment, handlers and service.",
  description:
    "PLACEHOLDER: JB Elite supplies semiconductor test handlers, test equipment and spare parts, and supports them with service across the region.",
  // Set to true once the address, phone, email and served regions below are confirmed; until then they stay out of
  // the search-engine structured data (they still show on the page, marked PLACEHOLDER).
  contactConfirmed: false,
  // PLACEHOLDER: entities/offices. Confirm which entities publish a public address.
  entities: [
    { code: "PH", name: "Philippines" },
    { code: "TH", name: "Thailand" },
    { code: "SG", name: "Singapore" },
    { code: "US", name: "United States" },
  ],
  // PLACEHOLDER: address and contact points.
  address: {
    line1: "PLACEHOLDER street address",
    line2: "PLACEHOLDER city, postcode",
    country: "PLACEHOLDER country",
  },
  phone: "+00 000 000 0000", // PLACEHOLDER
  email: "sales@example.com", // PLACEHOLDER
  hours: "PLACEHOLDER: Mon to Fri, office hours in local time", // PLACEHOLDER
  // Used by the Organization JSON-LD. PLACEHOLDER until the client confirms the domain.
  foundingLocation: "PLACEHOLDER",
  copyrightHolder: "JB Elite",
  nav: [
    { href: "/about", label: "About" },
    { href: "/products", label: "Products" },
    { href: "/services", label: "Services" },
    { href: "/contact", label: "Contact" },
  ],
} as const;
