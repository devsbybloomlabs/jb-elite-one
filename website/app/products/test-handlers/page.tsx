import type { Metadata } from "next";
import { getCategory } from "@/content/products";
import { ProductCategoryView } from "@/components/ProductCategoryView";

const category = getCategory("test-handlers")!;

export const metadata: Metadata = {
  title: category.title,
  description: category.intro,
  alternates: { canonical: "/products/test-handlers" },
};

export default function UtestUhandlersPage() {
  return <ProductCategoryView category={category} />;
}
