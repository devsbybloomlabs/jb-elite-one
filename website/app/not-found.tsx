import Link from "next/link";
import { PageHero } from "@/components/PageHero";

export const metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <>
      <PageHero title="Page not found" intro="The page you are looking for has moved or does not exist." />
      <section className="mx-auto max-w-[1440px] px-4 pb-24 md:px-10">
        <div className="flex flex-col gap-4 sm:flex-row">
          <Link href="/" className="btn-primary">Back to home</Link>
          <Link href="/products" className="btn-secondary">Browse products</Link>
        </div>
      </section>
    </>
  );
}
