import { Moon, Sun } from "lucide-react";
import { cn } from "@/lib/utils";

export type BfTheme = "porcelain" | "abyssal";

export function ThemeToggle({
  theme,
  onToggle,
  className,
}: {
  theme: BfTheme;
  onToggle: () => void;
  className?: string;
}) {
  const dark = theme === "abyssal";
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-label={dark ? "Switch to Porcelain Light" : "Switch to Abyssal Dark"}
      title={dark ? "Porcelain Light" : "Abyssal Dark"}
      className={cn(
        "relative inline-flex h-9 w-[74px] items-center rounded-full border border-hairline bg-canvas/80 p-1 transition-colors",
        className
      )}
    >
      <span
        className={cn(
          "absolute h-7 w-[30px] rounded-full bg-panel shadow-sm transition-transform duration-300",
          dark ? "translate-x-[34px]" : "translate-x-0"
        )}
        style={{ boxShadow: "0 2px 8px rgba(15,23,42,0.12)" }}
      />
      <span className={cn("relative z-10 grid h-7 w-[30px] place-items-center", !dark ? "text-accent" : "text-muted")}>
        <Sun className="h-3.5 w-3.5" />
      </span>
      <span className={cn("relative z-10 grid h-7 w-[30px] place-items-center", dark ? "text-accent" : "text-muted")}>
        <Moon className="h-3.5 w-3.5" />
      </span>
    </button>
  );
}
