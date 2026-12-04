import Link from "next/link";

export function RequestQuoteLink({ product, className = "" }: { product?: string; className?: string }) {
  const href = product ? `/contact?type=rfq&product=${encodeURIComponent(product)}` : "/contact?type=rfq";
  return (
    <Link href={href} className={`btn-primary ${className}`}>
      Request a quote{product ? <span className="sr-only"> for {product}</span> : null}
    </Link>
  );
}
