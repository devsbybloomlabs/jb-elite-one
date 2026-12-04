import {
  BarChart3, Bot, Boxes, CheckSquare, Coins, Headset, Inbox, LayoutGrid, Lightbulb, MapPin, Megaphone, Receipt, Shield, ShoppingCart, Target, Truck,
  Users, Wrench,
} from "lucide-react";

export const MODULE_META = {
  dashboard: { icon: LayoutGrid, path: "/dashboard" },
  sales: { icon: BarChart3, path: "/sales" },
  field: { icon: MapPin, path: "/field" },
  inventory: { icon: Boxes, path: "/inventory" },
  purchasing: { icon: ShoppingCart, path: "/purchasing" },
  logistics: { icon: Truck, path: "/logistics" },
  finance: { icon: Coins, path: "/finance" },
  expenses: { icon: Receipt, path: "/expenses" },
  hr: { icon: Users, path: "/hr" },
  kpi: { icon: Target, path: "/kpi" },
  service: { icon: Wrench, path: "/service" },
  intel: { icon: Lightbulb, path: "/intel" },
  marketing: { icon: Megaphone, path: "/marketing" },
  comms: { icon: Inbox, path: "/comms" },
  support: { icon: Headset, path: "/support" },
  ai: { icon: Bot, path: "/ai/reviews" },
  approvals: { icon: CheckSquare, path: "/approvals" },
  admin: { icon: Shield, path: "/admin" },
};

export const modulePath = (key) => MODULE_META[key]?.path || `/m/${key}`;
