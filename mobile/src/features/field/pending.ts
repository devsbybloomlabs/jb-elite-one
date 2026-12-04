// Live view of queued writes for a screen (MOB-05). Calls `onSent` when one of them has gone through, so the screen
// can reload the record from the server. Parked items stay listed until the user retries or removes them.
import { useEffect, useRef, useState } from "react";
import { OutboxItem, outbox } from "@/lib/outbox";

export function usePending(match: (i: OutboxItem) => boolean, onSent?: () => void): OutboxItem[] {
  const [items, setItems] = useState<OutboxItem[]>([]);
  const matchRef = useRef(match);
  const sentRef = useRef(onSent);
  matchRef.current = match;
  sentRef.current = onSent;
  useEffect(() => {
    let known: OutboxItem[] = [];
    return outbox.subscribe((all) => {
      const mine = all.filter((i) => matchRef.current(i));
      const ids = new Set(mine.map((i) => i.id));
      const gone = known.some((i) => !ids.has(i.id) && i.status !== "parked");
      known = mine;
      setItems(mine);
      if (gone) sentRef.current?.();
    });
  }, []);
  return items;
}
