// WEB-05: client-side validation and submit for POST {API}/api/public/inquiry.
// Limits mirror backend/app/modules/public/router.py. The backend stays the authority.
import { API_URL } from "./site-url";

export type Kind = "contact" | "rfq";

export type Item = { part: string; qty: string };

export type InquiryValues = {
  kind: Kind;
  name: string;
  email: string;
  company: string;
  phone: string;
  country: string;
  message: string;
  items: Item[];
  website: string; // honeypot, always sent empty by real visitors
};

export type FieldErrors = Partial<Record<"name" | "email" | "company" | "phone" | "country" | "message" | "items", string>> & {
  form?: string;
  itemRows?: Record<number, { part?: string; qty?: string }>;
};

export const LIMITS = {
  nameMin: 2,
  nameMax: 120,
  companyMax: 160,
  phoneMax: 40,
  messageMax: 4000,
  contactMessageMin: 5,
  itemsMax: 50,
  partMax: 120,
  qtyMin: 1,
  qtyMax: 1_000_000,
};

const EMAIL_RX = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export function emptyValues(kind: Kind, product?: string): InquiryValues {
  return {
    kind,
    name: "",
    email: "",
    company: "",
    phone: "",
    country: "",
    message: "",
    items: kind === "rfq" ? [{ part: product ?? "", qty: "1" }] : [],
    website: "",
  };
}

export function validate(v: InquiryValues): FieldErrors {
  const e: FieldErrors = {};
  const name = v.name.trim();
  if (name.length < LIMITS.nameMin) e.name = `Enter your name (at least ${LIMITS.nameMin} characters).`;
  else if (name.length > LIMITS.nameMax) e.name = `Keep your name under ${LIMITS.nameMax} characters.`;

  const email = v.email.trim();
  if (!email) e.email = "Enter your work email address.";
  else if (email.length > 254 || !EMAIL_RX.test(email)) e.email = "Enter a valid email address, for example name@company.com.";

  if (v.company.trim().length > LIMITS.companyMax) e.company = `Keep the company name under ${LIMITS.companyMax} characters.`;
  if (v.phone.trim().length > LIMITS.phoneMax) e.phone = `Keep the phone number under ${LIMITS.phoneMax} characters.`;

  const message = v.message.trim();
  if (message.length > LIMITS.messageMax) e.message = `Keep your message under ${LIMITS.messageMax} characters.`;

  if (v.kind === "contact") {
    if (message.length < LIMITS.contactMessageMin) e.message = `Tell us a little about what you need (at least ${LIMITS.contactMessageMin} characters).`;
  } else {
    const rows: NonNullable<FieldErrors["itemRows"]> = {};
    // a row without a part is left out of the request (toPayload), so it only counts once a part is typed
    const filled = v.items.filter((i) => i.part.trim());
    if (v.items.length > LIMITS.itemsMax) e.items = `Add up to ${LIMITS.itemsMax} items per request.`;
    v.items.forEach((item, idx) => {
      const r: { part?: string; qty?: string } = {};
      const part = item.part.trim();
      // the starting row has qty "1" and no part: untouched, it is blank (a message alone is enough)
      const qtyTouched = item.qty.trim() !== "" && item.qty.trim() !== "1";
      if (!part && qtyTouched) r.part = "Enter the part number or product name.";
      else if (part.length > LIMITS.partMax) r.part = `Keep part names under ${LIMITS.partMax} characters.`;
      const qtyNum = Number(item.qty);
      if (part || qtyTouched) {
        if (!item.qty.trim() || !Number.isInteger(qtyNum) || qtyNum < LIMITS.qtyMin || qtyNum > LIMITS.qtyMax)
          r.qty = `Enter a whole quantity from ${LIMITS.qtyMin} to ${LIMITS.qtyMax.toLocaleString("en-US")}.`;
      }
      if (r.part || r.qty) rows[idx] = r;
    });
    if (Object.keys(rows).length) e.itemRows = rows;
    if (!filled.length && !message) e.items = "Add at least one part, or describe what you need below.";
  }
  return e;
}

export function toPayload(v: InquiryValues) {
  const payload: Record<string, unknown> = {
    kind: v.kind,
    name: v.name.trim(),
    email: v.email.trim(),
    message: v.message.trim(),
    website: v.website,
  };
  if (v.company.trim()) payload.company = v.company.trim();
  if (v.phone.trim()) payload.phone = v.phone.trim();
  if (v.country && v.country !== "OTHER") payload.country = v.country;
  if (v.kind === "rfq") {
    payload.items = v.items
      .filter((i) => i.part.trim())
      .map((i) => ({ part: i.part.trim(), qty: Number(i.qty) }));
  }
  return payload;
}

export type SubmitResult =
  | { status: "ok"; message: string }
  | { status: "invalid"; errors: FieldErrors }
  | { status: "error"; message: string };

const GENERIC_ERROR = "We could not send your message. Please check your connection and try again.";

/** Maps FastAPI's 422 detail (array of {loc, msg} or a string) onto our field names. */
export function mapServerDetail(detail: unknown): FieldErrors {
  const errors: FieldErrors = {};
  if (typeof detail === "string") {
    errors.form = detail;
    return errors;
  }
  if (!Array.isArray(detail)) return errors;
  const fields = new Set(["name", "email", "company", "phone", "country", "message", "items"]);
  for (const d of detail as Array<{ loc?: unknown[]; msg?: string }>) {
    const loc = Array.isArray(d.loc) ? d.loc.filter((x) => x !== "body") : [];
    const field = String(loc[0] ?? "");
    const msg = d.msg ?? "Check this field.";
    if (field === "items" && typeof loc[1] === "number") {
      const key = loc[2] === "qty" ? "qty" : "part";
      const row = loc[1] as number;
      errors.itemRows = { ...(errors.itemRows ?? {}), [row]: { ...(errors.itemRows?.[row] ?? {}), [key]: msg } };
    } else if (fields.has(field)) {
      (errors as Record<string, string>)[field] = msg;
    } else {
      errors.form = msg;
    }
  }
  return errors;
}

export async function submitInquiry(v: InquiryValues): Promise<SubmitResult> {
  const errors = validate(v);
  if (Object.keys(errors).length) return { status: "invalid", errors };
  try {
    const res = await fetch(`${API_URL}/api/public/inquiry`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(toPayload(v)),
    });
    if (res.status === 202) {
      const body = (await res.json().catch(() => ({}))) as { message?: string };
      return { status: "ok", message: body.message || "Thank you. Your message has been received." };
    }
    if (res.status === 422) {
      const body = (await res.json().catch(() => ({}))) as { detail?: unknown };
      return { status: "invalid", errors: mapServerDetail(body.detail) };
    }
    return { status: "error", message: GENERIC_ERROR };
  } catch {
    return { status: "error", message: GENERIC_ERROR };
  }
}
