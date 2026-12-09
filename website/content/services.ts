// PLACEHOLDER: service list and descriptions are placeholders until the client confirms what they offer (WEB-03).

export type ServiceItem = {
  name: string; // PLACEHOLDER
  summary: string; // PLACEHOLDER
};

export const servicesPage = {
  title: "Services", // PLACEHOLDER
  intro:
    "PLACEHOLDER: Describe the service model (on-site, depot, remote support) and response coverage. Confirm service levels before publishing.",
  items: [
    { name: "Installation and commissioning", summary: "PLACEHOLDER: what installation covers." },
    { name: "Preventive maintenance", summary: "PLACEHOLDER: scheduled maintenance visits and reports." },
    { name: "Repair and troubleshooting", summary: "PLACEHOLDER: fault diagnosis and repair scope." },
    { name: "Calibration", summary: "PLACEHOLDER: calibration scope and standards referenced." },
    { name: "Spare parts supply", summary: "PLACEHOLDER: parts availability and delivery terms." },
  ] as ServiceItem[],
  // PLACEHOLDER: the before/after illustration under the service list. It is a drawing of a test signal, not measured data.
  compare: {
    title: "What a service visit changes", // PLACEHOLDER
    body: "PLACEHOLDER: one sentence on how maintenance and calibration bring a handler back to a clean, stable signal.",
    caption: "Illustration only, not measured data. Drag the handle or use the arrow keys to compare.",
    beforeLabel: "Before",
    afterLabel: "After",
  },
  // PLACEHOLDER: the image slot shown beside the service list.
  imageAlt: "PLACEHOLDER image slot: service engineer at work",
};
