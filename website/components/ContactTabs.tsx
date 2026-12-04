"use client";

import { useEffect, useState } from "react";
import { contactPage } from "@/content/contact";
import { InquiryForm } from "./InquiryForm";
import { Kind } from "@/lib/inquiry";

const TABS: { kind: Kind; label: string }[] = [
  { kind: "contact", label: "Contact us" },
  { kind: "rfq", label: "Request a quote" },
];

// Reads ?type=rfq and ?product= on the client so the page stays fully static.
export function ContactTabs() {
  const [kind, setKind] = useState<Kind>("contact");
  const [product, setProduct] = useState<string | undefined>(undefined);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("type") === "rfq") setKind("rfq");
    const p = params.get("product");
    if (p) setProduct(p.slice(0, 120));
  }, []);

  const onKey = (e: React.KeyboardEvent<HTMLButtonElement>) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const next = kind === "contact" ? "rfq" : "contact";
    setKind(next);
    requestAnimationFrame(() => document.getElementById(`tab-${next}`)?.focus());
  };

  return (
    <div>
      <div role="tablist" aria-label="Choose a form" className="flex border-b-2 border-steel">
        {TABS.map((t) => (
          <button
            key={t.kind}
            id={`tab-${t.kind}`}
            type="button"
            role="tab"
            aria-selected={kind === t.kind}
            aria-controls="inquiry-panel"
            tabIndex={kind === t.kind ? 0 : -1}
            onKeyDown={onKey}
            onClick={() => setKind(t.kind)}
            className={`min-h-12 flex-1 px-4 py-3 text-base font-semibold md:flex-none md:px-8 ${
              kind === t.kind ? "border-b-4 border-jb -mb-[2px] text-ink" : "text-muted hover:text-ink"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div id="inquiry-panel" role="tabpanel" aria-labelledby={`tab-${kind}`} className="pt-10">
        <InquiryForm
          key={kind}
          kind={kind}
          product={kind === "rfq" ? product : undefined}
          copy={kind === "rfq" ? contactPage.rfqIntro : contactPage.intro}
        />
      </div>
    </div>
  );
}
