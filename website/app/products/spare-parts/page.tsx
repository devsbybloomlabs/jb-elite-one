import type { Metadata } from "next";
import { getCategory } from "@/content/products";
import { ProductCategoryView } from "@/components/ProductCategoryView";

const category = getCategory("spare-parts")!;

export const metadata: Metadata = {
  title: category.title,
  description: category.intro,
  alternates: { canonical: "/products/spare-parts" },
};

export default function UspareUpartsPage() {
  return <ProductCategoryView category={category} />;
}
