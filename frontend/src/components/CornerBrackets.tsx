import { cn } from "@/lib/utils";

type CornerBracketsProps = {
  /** inset from the edges in px */
  inset?: number;
  /** bracket arm length in px */
  size?: number;
  className?: string;
  tone?: "accent" | "muted";
};

/**
 * Swiss-FUI registration brackets (┌ ┐ └ ┘) drawn with pure CSS borders.
 * Zero canvas layers, zero animation libraries — safe on 4 GB laptops.
 */
export function CornerBrackets({ inset = 14, size = 16, className, tone = "accent" }: CornerBracketsProps) {
  const color =
    tone === "accent" ? "rgb(var(--bf-accent-rgb) / 0.55)" : "rgb(var(--bf-muted-rgb) / 0.35)";
  const base: React.CSSProperties = { position: "absolute", width: size, height: size, borderColor: color, pointerEvents: "none" };
  return (
    <div className={cn("pointer-events-none absolute inset-0", className)} aria-hidden="true">
      <span style={{ ...base, top: inset, left: inset, borderTopWidth: 1, borderLeftWidth: 1 }} />
      <span style={{ ...base, top: inset, right: inset, borderTopWidth: 1, borderRightWidth: 1 }} />
      <span style={{ ...base, bottom: inset, left: inset, borderBottomWidth: 1, borderLeftWidth: 1 }} />
      <span style={{ ...base, bottom: inset, right: inset, borderBottomWidth: 1, borderRightWidth: 1 }} />
    </div>
  );
}
