import {
  BarChart3, Bot, Boxes, CheckSquare, Coins, LayoutGrid, Megaphone, Receipt, Shield, ShoppingCart, Target, Truck, Users, Wrench,
} from "lucide-react";

export const MODULE_META = {
  dashboard: { icon: LayoutGrid, path: "/dashboard" },
  sales: { icon: BarChart3, phase: "P1" },
  inventory: { icon: Boxes, phase: "P1" },
  purchasing: { icon: ShoppingCart, phase: "P1" },
  logistics: { icon: Truck, phase: "P1" },
  finance: { icon: Coins, phase: "P4" },
  expenses: { icon: Receipt, phase: "P5" },
  hr: { icon: Users, phase: "P5" },
  kpi: { icon: Target, phase: "P5" },
  service: { icon: Wrench, phase: "P6" },
  marketing: { icon: Megaphone, phase: "P8a" },
  ai: { icon: Bot, path: "/ai/reviews" },
  approvals: { icon: CheckSquare, path: "/approvals" },
  admin: { icon: Shield, path: "/admin" },
};

export const modulePath = (key) => MODULE_META[key]?.path || `/m/${key}`;
