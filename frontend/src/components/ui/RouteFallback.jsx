import PageLoad from "@/components/ui/motion/PageLoad";
import { SkeletonRows } from "@/components/ui/Skeleton";

/** The Suspense fallback for a lazy module body or tab: a skeleton at once, the lattice loader joining it if it is slow
 *  (the same pair DataTable uses). Never `fallback={null}`, which leaves a blank page while a chunk downloads. */
export default function RouteFallback({ rows = 6 }) {
  return <div className="relative"><SkeletonRows rows={rows} /><PageLoad overlay /></div>;
}
