// Live view of the offline queue for screens that show pending work.
import { useEffect, useState } from "react";
import { outbox, OutboxItem } from "@/lib/outbox";

export function useOutboxItems(): OutboxItem[] {
  const [items, setItems] = useState<OutboxItem[]>([]);
  useEffect(() => outbox.subscribe(setItems), []);
  return items;
}
