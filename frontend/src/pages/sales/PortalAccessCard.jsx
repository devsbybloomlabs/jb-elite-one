// CSX-02 staff view of a customer's portal access (owned by the portal agent)
import { Card } from "@/components/biz";

export default function PortalAccessCard({ customer }) {
  return <Card title="Customer portal">Portal access for {customer.name}</Card>;
}
