/** Two small buttons, Excel and CSV, for a report that downloads from `path` with the same filters as the screen. */
import { Download } from "lucide-react";
import { Button } from "@/components/ui";
import { downloadFile } from "@/lib/api";

export default function ExportMenu({ path, params, disabled }) {
  return (
    <div className="flex items-center gap-1" role="group" aria-label="Export">
      <Button variant="ghost" disabled={disabled} onClick={() => downloadFile(path, { ...params, fmt: "xlsx" }, "report.xlsx")}><Download size={15} aria-hidden /> Excel</Button>
      <Button variant="ghost" disabled={disabled} onClick={() => downloadFile(path, { ...params, fmt: "csv" }, "report.csv")}>CSV</Button>
    </div>
  );
}
