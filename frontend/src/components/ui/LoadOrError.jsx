import { Alert, Button } from "@/components/ui";
import { SkeletonRows } from "@/components/ui/Skeleton";

/**
 * What a data block shows until it has data: a skeleton while it loads, the error with a Try again button when it
 * failed, nothing when there is nothing to load. Use it as an early return so a block is never a blank space:
 *
 *   const api = useApi(path);
 *   const gate = loadGate(api);
 *   if (gate) return gate;
 *
 * `api` is what useApi returns (data, error, loading, reload). `rows` sizes the skeleton, `card` puts it in a card.
 */
export function loadGate({ data, error, loading, reload }, { rows = 4, card = false } = {}) {
  if (error) return <Alert action={reload && <Button variant="ghost" onClick={reload}>Try again</Button>}>{error}</Alert>;
  if (data || !loading) return null;
  const skeleton = <SkeletonRows rows={rows} />;
  return card ? <div className="card p-4">{skeleton}</div> : skeleton;
}

export default function LoadOrError({ state, rows, card, children }) {
  return loadGate(state, { rows, card }) || children;
}
