import { Badge } from "@/components/ui";

export default function AtSite({ checkin }) {
  if (!checkin) return null;
  if (checkin.in_radius == null) return <Badge tone="blue">pin set</Badge>;
  return checkin.in_radius
    ? <Badge tone="green">at site · {checkin.distance_m} m</Badge>
    : <Badge tone="red">off site · {(checkin.distance_m / 1000).toFixed(1)} km away</Badge>;
}
