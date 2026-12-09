/**
 * Shiny Text (after React Bits'): a soft light sweeps across a status line, for "JB AI is working". The sweep is a
 * background-clip gradient in the theme's foreground, so it reads in light and dark. Reduced motion: plain text.
 */
import { cn } from "@/lib/utils";

export default function ShinyText({ children, className }) {
  return <span className={cn("jb-shiny", className)}>{children}</span>;
}
