import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/site-url";

export const dynamic = "force-static";

const paths = [
  "/",
  "/about",
  "/products",
  "/products/test-handlers",
  "/products/equipment",
  "/products/spare-parts",
  "/services",
  "/contact",
];

export default function sitemap(): MetadataRoute.Sitemap {
  return paths.map((p) => ({ url: `${SITE_URL}${p}`, changeFrequency: "monthly", priority: p === "/" ? 1 : 0.7 }));
}
