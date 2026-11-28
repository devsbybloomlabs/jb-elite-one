import { useParams } from "react-router-dom";
import { MODULE_META } from "@/components/layout/nav";
import { useAuth } from "@/lib/auth";
import { PageHeader } from "@/components/ui";

export default function ModulePlaceholder() {
  const { key } = useParams();
  const { modules } = useAuth();
  const mod = modules.find((m) => m.key === key);
  const meta = MODULE_META[key];
  if (!mod) return <PageHeader title="Not available" sub="You don't have access to this module." />;
  const Icon = meta?.icon;
  return (
    <>
      <PageHeader title={mod.label} />
      <div className="card grid place-items-center gap-3 px-6 py-16 text-center">
        {Icon && <Icon size={28} className="text-jb" />}
        <p className="text-base font-semibold">This module is being built</p>
        <p className="max-w-md text-sm text-white/50">It arrives in build phase {meta?.phase}. Access, approvals, notifications and exports are already in place for it.</p>
      </div>
    </>
  );
}
