// Where BloomConnect lives inside JB Elite One: its own page, /connect (the Sales group of the sidebar), one section per area.
// Connect's own app serves them under /v2 (chats, contacts; deals and tasks stay out); a contact's chat is /v2/chats/<contactId>.
export const CONNECT_SECTIONS = [
  { key: "chats", label: "Chats" },
  { key: "contacts", label: "Contacts" },
  // P27 (FLOW3-R2): Connect's Deals and Tasks tabs are gone; JB's Pipeline and The Desk are the source of truth, and a stage
  // edited in Connect would be overwritten by the next mirror. Old /connect/deals and /tasks links land on Chats.
];

/** The address of a Connect section inside JB Elite, optionally a contact's own chat. */
export const connectRoute = (section = "chats", id) =>
  id ? `/connect/${CONNECT_SECTIONS.some((s) => s.key === section) ? section : "chats"}/${encodeURIComponent(id)}` : "/connect";

/** The path inside Connect's own app for that section. */
export const connectAppPath = (section = "chats", id) =>
  `/v2/${CONNECT_SECTIONS.some((s) => s.key === section) ? section : "chats"}${id ? `/${encodeURIComponent(id)}` : ""}`;

/** Old addresses (`#connect=/contacts`, `?bloom=connect`) map onto the page. */
export const fromLegacy = (p) => connectRoute(String(p || "/chats").replace(/^\//, "").split("/")[0] || "chats");
