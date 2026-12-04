// PLACEHOLDER: product taxonomy and every product name, summary and image slot below are placeholders (WEB-03).
// Product names are invented labels for layout only. Do not publish them as real models.

export type ProductItem = {
  name: string; // PLACEHOLDER
  summary: string; // PLACEHOLDER
};

export type ProductCategory = {
  slug: "test-handlers" | "equipment" | "spare-parts";
  navLabel: string;
  title: string; // PLACEHOLDER
  intro: string; // PLACEHOLDER
  items: ProductItem[];
  imageAlt: string; // PLACEHOLDER: describes the image slot until the client supplies a photo
  imageCaption: string; // PLACEHOLDER
};

export const productCategories: ProductCategory[] = [
  {
    slug: "test-handlers",
    navLabel: "Test handlers",
    title: "Test handlers",
    intro:
      "PLACEHOLDER: Describe the handler range, the package types it supports and the throughput it is rated for. Confirm all specifications with the client before publishing.",
    items: [
      { name: "Placeholder handler series A", summary: "PLACEHOLDER: short product summary and key feature." },
      { name: "Placeholder handler series B", summary: "PLACEHOLDER: short product summary and key feature." },
      { name: "Placeholder turret handler", summary: "PLACEHOLDER: short product summary and key feature." },
    ],
    imageAlt: "PLACEHOLDER image slot: test handler photograph",
    imageCaption: "PLACEHOLDER: photograph of a test handler (client to supply)",
  },
  {
    slug: "equipment",
    navLabel: "Test equipment",
    title: "Test equipment",
    intro:
      "PLACEHOLDER: Describe the test equipment range, the test applications it covers and the brands carried. Confirm which brands may be named publicly.",
    items: [
      { name: "Placeholder tester model 1", summary: "PLACEHOLDER: short product summary and application." },
      { name: "Placeholder probe station", summary: "PLACEHOLDER: short product summary and application." },
      { name: "Placeholder measurement system", summary: "PLACEHOLDER: short product summary and application." },
    ],
    imageAlt: "PLACEHOLDER image slot: test equipment photograph",
    imageCaption: "PLACEHOLDER: photograph of test equipment (client to supply)",
  },
  {
    slug: "spare-parts",
    navLabel: "Spare parts",
    title: "Spare parts",
    intro:
      "PLACEHOLDER: Describe how spare parts are sourced, stocked and shipped, and which equipment they support. Confirm lead-time wording with the client.",
    items: [
      { name: "Placeholder kit: contact and socket parts", summary: "PLACEHOLDER: wear parts for handler contact sets." },
      { name: "Placeholder kit: pneumatic components", summary: "PLACEHOLDER: valves, fittings and seals." },
      { name: "Placeholder kit: electronic boards", summary: "PLACEHOLDER: control and interface boards." },
    ],
    imageAlt: "PLACEHOLDER image slot: spare parts photograph",
    imageCaption: "PLACEHOLDER: photograph of spare parts (client to supply)",
  },
];

export const productsOverview = {
  // PLACEHOLDER
  title: "Products",
  intro:
    "PLACEHOLDER: One paragraph introducing the three product lines and who they serve. Confirm the wording with the client.",
};

export function getCategory(slug: string): ProductCategory | undefined {
  return productCategories.find((c) => c.slug === slug);
}
