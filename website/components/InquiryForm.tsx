"use client";

import { useEffect, useRef, useState } from "react";
import { countryOptions } from "@/content/contact";
import { emptyValues, FieldErrors, InquiryValues, Kind, LIMITS, submitInquiry } from "@/lib/inquiry";

const inputCls =
  "mt-2 block w-full min-h-12 border-2 border-steel bg-white px-4 py-3 text-base text-ink placeholder:text-muted/70 focus:border-jb focus:outline-none aria-[invalid=true]:border-red-700";
const labelCls = "block text-base font-semibold";
const errCls = "mt-2 text-sm font-medium text-red-700";

export function InquiryForm({ kind, product, copy }: { kind: Kind; product?: string; copy: string }) {
  const [values, setValues] = useState<InquiryValues>(() => emptyValues(kind, product));
  const [errors, setErrors] = useState<FieldErrors>({});
  const [status, setStatus] = useState<"idle" | "sending" | "ok" | "error">("idle");
  const [banner, setBanner] = useState("");
  const alertRef = useRef<HTMLDivElement>(null);

  // Reset when the mode changes (tab switch). Product prefill applies only to RFQ.
  useEffect(() => {
    setValues(emptyValues(kind, product));
    setErrors({});
    setStatus("idle");
    setBanner("");
  }, [kind, product]);

  const set = <K extends keyof InquiryValues>(key: K, val: InquiryValues[K]) => setValues((v) => ({ ...v, [key]: val }));
  const setItem = (idx: number, key: "part" | "qty", val: string) =>
    setValues((v) => ({ ...v, items: v.items.map((it, i) => (i === idx ? { ...it, [key]: val } : it)) }));

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (status === "sending") return;
    setStatus("sending");
    setBanner("");
    const result = await submitInquiry(values);
    if (result.status === "ok") {
      setStatus("ok");
      setBanner(result.message);
      setValues(emptyValues(kind));
      setErrors({});
    } else if (result.status === "invalid") {
      setStatus("idle");
      setErrors(result.errors);
      if (result.errors.form) setBanner(result.errors.form);
      requestAnimationFrame(() => {
        const first = document.querySelector<HTMLElement>("[aria-invalid='true']");
        first?.focus();
      });
    } else {
      setStatus("error");
      setBanner(result.message);
    }
    requestAnimationFrame(() => alertRef.current?.focus());
  }

  const sending = status === "sending";
  const isRfq = kind === "rfq";

  return (
    <form onSubmit={onSubmit} noValidate aria-describedby="form-copy" className="relative w-full">
      <p id="form-copy" className="text-lg text-muted">{copy}</p>

      <div
        ref={alertRef}
        tabIndex={-1}
        role={status === "ok" ? "status" : "alert"}
        aria-live="polite"
        className={`mt-6 outline-none ${banner ? "" : "hidden"} ${status === "ok" ? "border-l-4 border-jb bg-jb-soft p-5 text-ink" : "border-l-4 border-red-700 bg-red-50 p-5 text-ink"}`}
      >
        {banner}
      </div>

      {/* Honeypot: hidden from people and screen readers; bots tend to fill it. */}
      <div aria-hidden="true" className="absolute -left-[10000px] top-auto h-px w-px overflow-hidden">
        <label>
          Website (leave empty)
          <input
            type="text"
            name="website"
            tabIndex={-1}
            autoComplete="off"
            value={values.website}
            onChange={(e) => set("website", e.target.value)}
          />
        </label>
      </div>

      <div className="mt-8 grid gap-6 md:grid-cols-2">
        <div>
          <label htmlFor="f-name" className={labelCls}>Full name <span aria-hidden="true">*</span></label>
          <input id="f-name" name="name" autoComplete="name" required maxLength={LIMITS.nameMax} className={inputCls}
            value={values.name} onChange={(e) => set("name", e.target.value)} aria-invalid={!!errors.name}
            aria-describedby={errors.name ? "e-name" : undefined} />
          {errors.name ? <p id="e-name" className={errCls}>{errors.name}</p> : null}
        </div>
        <div>
          <label htmlFor="f-email" className={labelCls}>Work email <span aria-hidden="true">*</span></label>
          <input id="f-email" name="email" type="email" inputMode="email" autoComplete="email" required maxLength={254} className={inputCls}
            value={values.email} onChange={(e) => set("email", e.target.value)} aria-invalid={!!errors.email}
            aria-describedby={errors.email ? "e-email" : undefined} />
          {errors.email ? <p id="e-email" className={errCls}>{errors.email}</p> : null}
        </div>
        <div>
          <label htmlFor="f-company" className={labelCls}>Company</label>
          <input id="f-company" name="company" autoComplete="organization" maxLength={LIMITS.companyMax} className={inputCls}
            value={values.company} onChange={(e) => set("company", e.target.value)} aria-invalid={!!errors.company}
            aria-describedby={errors.company ? "e-company" : undefined} />
          {errors.company ? <p id="e-company" className={errCls}>{errors.company}</p> : null}
        </div>
        <div>
          <label htmlFor="f-phone" className={labelCls}>Phone</label>
          <input id="f-phone" name="phone" type="tel" autoComplete="tel" maxLength={LIMITS.phoneMax} className={inputCls}
            value={values.phone} onChange={(e) => set("phone", e.target.value)} aria-invalid={!!errors.phone}
            aria-describedby={errors.phone ? "e-phone" : undefined} />
          {errors.phone ? <p id="e-phone" className={errCls}>{errors.phone}</p> : null}
        </div>
        <div className="md:col-span-2">
          <label htmlFor="f-country" className={labelCls}>Country</label>
          <select id="f-country" name="country" autoComplete="country" className={inputCls}
            value={values.country} onChange={(e) => set("country", e.target.value)} aria-invalid={!!errors.country}
            aria-describedby={errors.country ? "e-country" : undefined}>
            <option value="">Select a country</option>
            {countryOptions.map((c) => (
              <option key={c.code} value={c.code}>{c.label}</option>
            ))}
          </select>
          {errors.country ? <p id="e-country" className={errCls}>{errors.country}</p> : null}
        </div>
      </div>

      {isRfq ? (
        <fieldset className="mt-10 border-0 p-0">
          <legend className="text-xl font-bold tracking-display">Parts you need</legend>
          <p className="mt-2 text-base text-muted">
            List each part or product with the quantity. Add up to {LIMITS.itemsMax} lines.
          </p>
          {errors.items ? <p className={errCls}>{errors.items}</p> : null}
          <ul className="mt-6 space-y-5">
            {values.items.map((item, idx) => {
              const rowErr = errors.itemRows?.[idx];
              return (
                <li key={idx} className="grid grid-cols-12 gap-3 md:gap-4">
                  <div className="col-span-12 md:col-span-7">
                    <label htmlFor={`item-part-${idx}`} className="block text-sm font-semibold">Part or product {idx + 1}</label>
                    <input id={`item-part-${idx}`} maxLength={LIMITS.partMax} className={inputCls}
                      value={item.part} onChange={(e) => setItem(idx, "part", e.target.value)}
                      aria-invalid={!!rowErr?.part} aria-describedby={rowErr?.part ? `e-part-${idx}` : undefined} />
                    {rowErr?.part ? <p id={`e-part-${idx}`} className={errCls}>{rowErr.part}</p> : null}
                  </div>
                  <div className="col-span-7 md:col-span-3">
                    <label htmlFor={`item-qty-${idx}`} className="block text-sm font-semibold">Quantity</label>
                    <input id={`item-qty-${idx}`} inputMode="numeric" className={inputCls}
                      value={item.qty} onChange={(e) => setItem(idx, "qty", e.target.value.replace(/[^0-9]/g, ""))}
                      aria-invalid={!!rowErr?.qty} aria-describedby={rowErr?.qty ? `e-qty-${idx}` : undefined} />
                    {rowErr?.qty ? <p id={`e-qty-${idx}`} className={errCls}>{rowErr.qty}</p> : null}
                  </div>
                  <div className="col-span-5 flex items-end md:col-span-2">
                    <button type="button" disabled={values.items.length === 1 && idx === 0 && !item.part}
                      onClick={() => setValues((v) => ({ ...v, items: v.items.filter((_, i) => i !== idx) }))}
                      className="min-h-12 w-full border-2 border-ink px-3 text-base font-semibold hover:bg-ink hover:text-white disabled:opacity-40">
                      Remove<span className="sr-only"> part {idx + 1}</span>
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
          <button type="button" disabled={values.items.length >= LIMITS.itemsMax}
            onClick={() => setValues((v) => ({ ...v, items: [...v.items, { part: "", qty: "1" }] }))}
            className="mt-6 min-h-12 border-2 border-ink px-5 text-base font-semibold hover:bg-ink hover:text-white disabled:opacity-40">
            Add another part
          </button>
        </fieldset>
      ) : null}

      <div className="mt-10">
        <label htmlFor="f-message" className={labelCls}>
          {isRfq ? "Anything else we should know" : "How can we help?"}{" "}
          {isRfq ? null : <span aria-hidden="true">*</span>}
        </label>
        <textarea id="f-message" name="message" rows={5} maxLength={LIMITS.messageMax} className={inputCls}
          value={values.message} onChange={(e) => set("message", e.target.value)} aria-invalid={!!errors.message}
          aria-describedby={errors.message ? "e-message" : undefined} />
        {errors.message ? <p id="e-message" className={errCls}>{errors.message}</p> : null}
      </div>

      <div className="mt-10">
        <button type="submit" disabled={sending} className="btn-primary w-full md:w-auto disabled:cursor-wait disabled:opacity-70">
          {sending ? "Sending..." : isRfq ? "Send quote request" : "Send message"}
        </button>
        <p className="mt-4 text-sm text-muted">
          We use your details only to reply to this request. Fields marked with * are required.
        </p>
      </div>
    </form>
  );
}
