import type { Metadata } from "next";
import { getCategory } from "@/content/products";
import { ProductCategoryView } from "@/components/ProductCategoryView";

const category = getCategory("equipment")!;

export const metadata: Metadata = {
  title: category.title,
  description: category.intro,
  alternates: { canonical: "/products/equipment" },
};

export default function UequipmentPage() {
  return <ProductCategoryView category={category} />;
}
