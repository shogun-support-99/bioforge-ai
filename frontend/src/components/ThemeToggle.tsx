import { Moon, Sun } from "lucide-react";
import { cn } from "@/lib/utils";

export type BfTheme = "porcelain" | "carbon";

export function ThemeToggle({
  theme,
  onToggle,
  className,
}: {
  theme: BfTheme;
  onToggle: () => void;
  className?: string;
}) {
  const isCarbon = theme === "carbon";
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-label={isCarbon ? "Switch to Porcelain Light" : "Switch to Carbon Dark"}
      title={isCarbon ? "Switch to light mode" : "Switch to dark mode"}
      className={cn(
        "relative inline-flex h-9 w-[62px] shrink-0 items-center rounded-lg border border-hairline bg-elevated p-1 transition-colors",
        className
      )}
    >
      <span
        className={cn(
          "absolute h-6 w-[26px] rounded-md border border-hairline bg-panel shadow-sm transition-transform duration-200",
          isCarbon ? "translate-x-[28px]" : "translate-x-0"
        )}
      />
      <span className={cn("relative z-10 grid h-6 w-[26px] place-items-center", !isCarbon ? "text-ink" : "text-muted")}>
        <Sun className="h-3.5 w-3.5" strokeWidth={1.5} />
      </span>
      <span className={cn("relative z-10 grid h-6 w-[26px] place-items-center", isCarbon ? "text-ink" : "text-muted")}>
        <Moon className="h-3.5 w-3.5" strokeWidth={1.5} />
      </span>
    </button>
  );
}
