/** The JB Elite companies, from /meta/companies (fetched once per page load), as select options. */
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

// shown until the API answers (and if it can't): the seeded group companies
const FALLBACK = [
  { value: "JBE-PH", label: "JB Elite Philippines", currency: "PHP" },
  { value: "JBE-TH", label: "JB Elite Thailand", currency: "THB" },
  { value: "JBE-SG", label: "JB Elite Singapore", currency: "SGD" },
  { value: "JBE-US", label: "JB Elite USA", currency: "USD" },
];
let cache = null;
let inflight = null;

function load() {
  inflight ||= api.get("/meta/companies")
    .then((r) => { cache = r.data.items.map((c) => ({ value: c.id, label: c.name || c.id, currency: c.currency })); return cache; })
    .catch(() => { inflight = null; return FALLBACK; });
  return inflight;
}

/** Every company in the group. */
export function useCompanies() {
  const [list, setList] = useState(cache || FALLBACK);
  useEffect(() => {
    let live = true;
    if (!cache) load().then((l) => live && setList(l));
    return () => { live = false; };
  }, []);
  return list;
}

/** Companies this user can see. */
export function useMyCompanies() {
  const { user } = useAuth();
  const all = useCompanies();
  const ids = user?.company_ids || [];
  return ids.includes("*") ? all : all.filter((c) => ids.includes(c.value));
}
