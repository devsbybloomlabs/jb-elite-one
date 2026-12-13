// P26A: where Bloom Connect lives inside JB Elite One. One page, /sales/connect, with a section per Connect area.
// Connect's own app serves them under /v2 (chats, contacts, deals, tasks); a contact's chat is /v2/chats/<contactId>.
export const CONNECT_SECTIONS = [
  { key: "chats", label: "Chats" },
  { key: "contacts", label: "Contacts" },
  { key: "deals", label: "Deals" },
  { key: "tasks", label: "Tasks" },
];

/** The address of a Connect section inside JB Elite, optionally a contact's own chat. */
export const connectRoute = (section = "chats", id) =>
  `/sales/connect/${CONNECT_SECTIONS.some((s) => s.key === section) ? section : "chats"}${id ? `/${encodeURIComponent(id)}` : ""}`;

/** The path inside Connect's own app for that section. */
export const connectAppPath = (section = "chats", id) =>
  `/v2/${CONNECT_SECTIONS.some((s) => s.key === section) ? section : "chats"}${id ? `/${encodeURIComponent(id)}` : ""}`;

/** Old addresses (`#connect=/contacts`, `?bloom=connect`) map onto the page. */
export const fromLegacy = (p) => connectRoute(String(p || "/chats").replace(/^\//, "").split("/")[0] || "chats");
