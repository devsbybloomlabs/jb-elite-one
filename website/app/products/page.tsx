import type { Metadata } from "next";
import Link from "next/link";
import { productCategories, productsOverview } from "@/content/products";
import { PageHero } from "@/components/PageHero";

export const metadata: Metadata = {
  title: "Products",
  description: productsOverview.intro,
  alternates: { canonical: "/products" },
};

export default function ProductsPage() {
  return (
    <>
      <PageHero title={productsOverview.title} intro={productsOverview.intro} />
      <section className="mx-auto max-w-[1440px] px-4 py-16 md:px-10 md:py-24" aria-label="Product lines">
        <ul className="divide-y divide-mist">
          {productCategories.map((c) => (
            <li key={c.slug}>
              <Link
                href={`/products/${c.slug}`}
                className="group flex items-center justify-between gap-6 py-10 text-4xl font-bold tracking-display hover:text-jb-deep md:text-6xl"
              >
                <span>{c.title}</span>
                <span aria-hidden="true" className="text-jb transition-transform group-hover:translate-x-2">&rarr;</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
