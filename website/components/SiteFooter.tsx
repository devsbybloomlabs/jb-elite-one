import Link from "next/link";
import { site } from "@/content/site";
import { PORTAL_URL } from "@/lib/site-url";

export function SiteFooter() {
  const year = new Date().getFullYear();
  return (
    <footer className="bg-ink text-white">
      <div className="mx-auto grid max-w-[1440px] gap-10 px-4 py-14 md:grid-cols-3 md:px-10">
        <div>
          <p className="text-2xl font-semibold tracking-display">{site.name}</p>
          <p className="mt-3 max-w-sm text-base text-white/80">{site.tagline}</p>
        </div>

        <address className="not-italic text-base leading-relaxed text-white/90">
          {/* PLACEHOLDER: address, phone and email are placeholders until the client batch (WEB-03). */}
          <p>{site.address.line1}</p>
          <p>{site.address.line2}</p>
          <p>{site.address.country}</p>
          <p className="mt-3">
            <a href={`tel:${site.phone.replace(/\s/g, "")}`} className="underline decoration-jb underline-offset-4">
              {site.phone}
            </a>
          </p>
          <p>
            <a href={`mailto:${site.email}`} className="underline decoration-jb underline-offset-4">
              {site.email}
            </a>
          </p>
        </address>

        <div className="flex flex-col gap-3 text-base">
          <nav aria-label="Footer">
            <ul className="flex flex-col gap-2">
              {site.nav.map((item) => (
                <li key={item.href}>
                  <Link href={item.href} className="text-white/90 hover:text-jb">
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
          <a href={PORTAL_URL} className="mt-3 font-semibold text-jb hover:text-white">
            Customer portal login
          </a>
        </div>
      </div>
      <div className="border-t border-white/20">
        <p className="mx-auto max-w-[1440px] px-4 py-5 text-sm text-white/80 md:px-10">
          &copy; {year} {site.copyrightHolder}. All rights reserved.
        </p>
      </div>
    </footer>
  );
}
