import * as React from "react";
import { cn } from "@/lib/utils";

export function Badge({
  className,
  tone = "neutral",
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { tone?: "neutral" | "accent" | "safe" | "alert" | "amber" }) {
  const tones = {
    neutral: "border-hairline bg-white/[0.03] text-muted",
    accent: "border-accent/30 bg-accent/10 text-accent",
    safe: "border-safe/30 bg-safe/10 text-safe",
    alert: "border-alert/30 bg-alert/10 text-alert",
    amber: "border-amber/30 bg-amber/10 text-amber",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.16em]",
        tones[tone],
        className
      )}
      {...props}
    />
  );
}
