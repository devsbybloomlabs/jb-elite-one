import { ProductCategory } from "@/content/products";
import { ImageSlot } from "./ImageSlot";
import { RequestQuoteLink } from "./RequestQuoteLink";
import { PageHero } from "./PageHero";

export function ProductCategoryView({ category }: { category: ProductCategory }) {
  return (
    <>
      <PageHero title={category.title} intro={category.intro} />
      <section className="mx-auto max-w-[1440px] px-4 py-16 md:px-10 md:py-24" aria-labelledby="items-heading">
        <div className="grid gap-12 md:grid-cols-12 md:gap-10">
          <div className="md:col-span-5">
            <ImageSlot label={category.imageCaption} alt={category.imageAlt} />
          </div>
          <div className="md:col-span-7">
            <h2 id="items-heading" className="text-3xl font-bold tracking-display md:text-4xl">
              {category.navLabel}
            </h2>
            <ul className="mt-8 divide-y divide-mist">
              {category.items.map((item) => (
                <li key={item.name} className="flex flex-col gap-4 py-7 md:flex-row md:items-center md:justify-between">
                  <div className="max-w-md">
                    <h3 className="text-xl font-semibold">{item.name}</h3>
                    <p className="mt-2 text-base text-muted">{item.summary}</p>
                  </div>
                  <RequestQuoteLink product={item.name} className="w-full shrink-0 md:w-auto" />
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>
    </>
  );
}
