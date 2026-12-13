/** Deal (opportunity) helpers shared by the pipeline board and the customer page: stage names and actions. */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { FilePlus2 } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Input, Select } from "@/components/ui";
import { FormDialog, useAction } from "@/components/biz";

export const STAGES = [
  { value: "lead", label: "Lead" }, { value: "rfq", label: "RFQ received" }, { value: "quoted", label: "Quoted" },
  { value: "won", label: "PO received" }, { value: "lost", label: "Lost" },
];
const STAGE_TONE = { lead: "neutral", rfq: "blue", quoted: "blue", won: "green", lost: "red" };
export const stageLabel = (s) => STAGES.find((x) => x.value === s)?.label || s;
/** Won and lost close a deal: the one closed test for every sales screen (mirrors backend sales/pipeline.CLOSED_STAGES). */
export const CLOSED_STAGES = ["won", "lost"];
export const isClosedStage = (s) => CLOSED_STAGES.includes(s);

export function StageBadge({ stage }) {
  return <Badge tone={STAGE_TONE[stage] || "neutral"}>{stageLabel(stage)}</Badge>;
}

/** "Create quotation" and a stage picker for one deal. Won comes only from a customer PO; lost asks for a reason. */
export function DealActions({ deal, onChanged, compact }) {
  const nav = useNavigate();
  const { can } = useAuth();
  const [run, busy] = useAction();
  const [lostOpen, setLostOpen] = useState(false);
  const [reason, setReason] = useState("");
  const closed = isClosedStage(deal.stage);
  const move = async (stage, extra = {}) => {
    const r = await run("stage", () => api.patch(`/opportunities/${deal.id}`, { stage, ...extra }), `Moved to ${stageLabel(stage)}`);
    if (r) { setLostOpen(false); onChanged?.(); }
  };
  const options = STAGES.filter((s) => s.value !== "won" || deal.stage === "won");
  return (
    <div className="flex flex-wrap items-center gap-2" onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()} role="presentation">
      {can("sales", "create") && !closed && (
        <Button variant="ghost" className={compact ? "px-2.5 py-1 text-xs" : ""} aria-label={`Create quotation for ${deal.title}`}
          onClick={() => nav(`/sales/quotations/new?customer=${deal.customer_code}&opportunity=${deal.id}`)}>
          <FilePlus2 size={14} /> Create quotation
        </Button>
      )}
      {can("sales", "edit") && deal.stage !== "won" && (
        <Select aria-label={`Stage of ${deal.title}`} className={compact ? "w-36 text-xs" : "w-40"} value={deal.stage} disabled={busy === "stage"}
          options={options}
          onChange={(e) => {
            const v = e.target.value;
            if (v === deal.stage) return;
            if (v === "lost") { setReason(""); setLostOpen(true); } else move(v);
          }} />
      )}
      <FormDialog open={lostOpen} onOpenChange={setLostOpen} title={`Mark "${deal.title}" lost`} submitLabel="Mark lost" busy={busy === "stage"}
        onSubmit={() => move("lost", { lost_reason: reason })}>
        <Input label="Why was it lost?" required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Customer chose a competitor" />
      </FormDialog>
    </div>
  );
}
