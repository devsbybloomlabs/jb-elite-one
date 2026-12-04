"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { site } from "@/content/site";
import { Logo } from "./Logo";
import { PORTAL_URL } from "@/lib/site-url";

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  // Escape closes the open mobile menu and returns focus to the Menu button (WAI disclosure pattern).
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        toggle.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);
  return (
    <header className="sticky top-0 z-40 bg-ink text-white">
      <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-4 px-4 py-3 md:px-10">
        <Link href="/" className="flex items-center gap-3 rounded-none" aria-label={`${site.name} home`}>
          <Logo />
          <span className="hidden text-lg font-semibold tracking-tight sm:inline">{site.name}</span>
        </Link>

        <button
          ref={toggle}
          type="button"
          className="min-h-11 min-w-11 border-2 border-white px-3 text-sm font-semibold md:hidden"
          aria-expanded={open}
          aria-controls="site-nav"
          onClick={() => setOpen((v) => !v)}
        >
          {open ? "Close" : "Menu"}
        </button>

        <nav
          id="site-nav"
          aria-label="Main"
          className={`${open ? "block" : "hidden"} absolute inset-x-0 top-full bg-ink px-4 pb-6 md:static md:block md:bg-transparent md:p-0`}
        >
          <ul className="flex flex-col gap-1 md:flex-row md:items-center md:gap-7">
            {site.nav.map((item) => (
              <li key={item.href}>
                <Link
                  href={item.href}
                  onClick={() => setOpen(false)}
                  className="block min-h-11 py-2 text-base font-medium text-white hover:text-jb md:py-1"
                >
                  {item.label}
                </Link>
              </li>
            ))}
            <li className="mt-3 md:ml-2 md:mt-0">
              <a href={PORTAL_URL} className="btn-primary w-full md:w-auto">
                Customer portal
              </a>
            </li>
          </ul>
        </nav>
      </div>
    </header>
  );
}
