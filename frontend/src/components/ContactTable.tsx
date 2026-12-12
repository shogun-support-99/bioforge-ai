import { useMemo, useState } from "react";
import { Droplets, Link2, ShieldAlert, Zap } from "lucide-react";
import type { ContactRow, ContactThresholds } from "@/lib/api";
import { cn, fixed } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";

type Props = {
  rows: ContactRow[];
  selectedId?: string | null;
  onSelect: (row: ContactRow) => void;
  thresholds?: ContactThresholds | null;
  loading?: boolean;
  className?: string;
};

const FILTERS = [
  { key: "all", label: "All" },
  { key: "hbond", label: "H-bonds" },
  { key: "hydrophobic", label: "Hydrophobic" },
  { key: "clash", label: "Clashes" },
  { key: "covalent", label: "Covalent" },
] as const;

const TONE: Record<string, "accent" | "amber" | "alert" | "safe"> = {
  hbond: "accent",
  hydrophobic: "amber",
  clash: "alert",
  covalent: "safe",
};

const TYPE_LABEL: Record<string, string> = {
  hbond: "H-bond",
  hydrophobic: "Hydrophobic",
  clash: "Clash",
  covalent: "Covalent",
};

function TypeIcon({ type }: { type: string }) {
  if (type === "hbond") return <Zap className="h-3 w-3" />;
  if (type === "hydrophobic") return <Droplets className="h-3 w-3" />;
  if (type === "covalent") return <Link2 className="h-3 w-3" />;
  return <ShieldAlert className="h-3 w-3" />;
}

export function ContactTable({
  rows,
  selectedId = null,
  onSelect,
  thresholds = null,
  loading = false,
  className,
}: Props) {
  const [filter, setFilter] = useState<(typeof FILTERS)[number]["key"]>("all");
  const counts = useMemo(() => {
    const base: Record<string, number> = {
      all: rows.length,
      hbond: 0,
      hydrophobic: 0,
      clash: 0,
      covalent: 0,
    };
    for (const row of rows) base[row.type] = (base[row.type] ?? 0) + 1;
    return base;
  }, [rows]);

  const visible = useMemo(
    () => (filter === "all" ? rows : rows.filter((row) => row.type === filter)),
    [filter, rows]
  );

  const thresholdFor = (type: string) => {
    if (type === "hbond") return thresholds?.hbond ?? 3.5;
    if (type === "hydrophobic") return thresholds?.hydrophobic ?? 4.0;
    if (type === "covalent") return 2.0;
    return thresholds?.clash ?? 2.5;
  };

  return (
    <div className={cn("flex h-full flex-col overflow-hidden rounded-xl border border-hairline bg-panel shadow-panel", className)}>
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-hairline px-4 py-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="grid h-5 w-5 place-items-center rounded-md border border-accent/30 bg-accent/10 text-accent-strong">
              <span className="h-1.5 w-1.5 rounded-full bg-accent" />
            </span>
            <h3 className="text-sm font-semibold tracking-tight">Contact table</h3>
          </div>
          <div className="mt-1 font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
            One closest contact per residue · click to focus
          </div>
        </div>
        <Badge tone="neutral" className="px-2 py-0.5 text-[9px]">
          {rows.length} rows
        </Badge>
      </div>

      <div className="flex flex-wrap items-center gap-1 border-b border-hairline bg-canvas/60 px-2 py-2">
        {FILTERS.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setFilter(item.key)}
            className={cn(
              "rounded-md border px-2 py-1 font-mono text-[9px] uppercase tracking-[0.1em] transition-colors",
              filter === item.key
                ? "border-accent/40 bg-accent/10 text-accent-strong"
                : "border-transparent text-muted hover:border-hairline hover:text-ink"
            )}
          >
            {item.label}
            <span className="ml-1 text-[8px] text-muted">{counts[item.key] ?? 0}</span>
          </button>
        ))}
      </div>

      <div className="min-h-0 flex-1 overflow-auto" tabIndex={0} role="region" aria-label="Scrollable contacts table">
        <table className="w-full border-collapse text-left">
          <thead className="sticky top-0 z-10 bg-panel">
            <tr className="border-b border-hairline">
              {["Residue", "Type", "Atoms", "Distance"].map((label) => (
                <th
                  key={label}
                  className={cn(
                    "px-3 py-2 font-mono text-[8px] uppercase tracking-[0.16em] text-muted",
                    label === "Atoms" && "hidden sm:table-cell"
                  )}
                >
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map((row) => {
              const selected = row.id === selectedId;
              const threshold = thresholdFor(row.type);
              const width = Math.min(100, (row.distance / Math.max(threshold, 0.1)) * 100);
              return (
                <tr
                  key={row.id}
                  tabIndex={0}
                  aria-selected={selected}
                  onClick={() => onSelect(row)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      onSelect(row);
                    }
                  }}
                  className={cn(
                    "group cursor-pointer border-b border-hairline/60 text-[10px] outline-none transition-colors",
                    "hover:bg-white/[0.03] focus-visible:bg-white/[0.04]",
                    selected && "bg-accent/[0.08]"
                  )}
                >
                  <td className={cn("border-l-2 px-3 py-2", selected ? "border-accent" : "border-transparent")}>
                    <div className="font-medium text-ink">{row.label}</div>
                    <div className="mt-0.5 font-mono text-[8px] uppercase tracking-[0.12em] text-muted">
                      chain {row.chain}
                    </div>
                  </td>
                  <td className="px-3 py-2">
                    <Badge tone={TONE[row.type] ?? "neutral"} className="gap-1 px-1.5 py-0 text-[8px] tracking-[0.08em]">
                      <TypeIcon type={row.type} />
                      {TYPE_LABEL[row.type] ?? row.type}
                    </Badge>
                  </td>
                  <td className="hidden px-3 py-2 font-mono text-[9px] text-muted sm:table-cell">
                    <span className="text-zinc-300">{row.protein_atom}</span>
                    <span className="mx-1 text-muted">···</span>
                    <span className="text-accent-strong">{row.ligand_atom}</span>
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex items-center justify-end gap-2">
                      <div className="hidden h-1 w-16 overflow-hidden rounded-full bg-elevated md:block">
                        <div
                          className={cn(
                            "h-full rounded-full",
                            row.type === "hbond" && "bg-accent",
                            row.type === "hydrophobic" && "bg-amber",
                            row.type === "clash" && "bg-alert",
                            row.type === "covalent" && "bg-safe"
                          )}
                          style={{ width: width + "%" }}
                        />
                      </div>
                      <span className="w-12 text-right font-mono text-[10px] text-ink">
                        {fixed(row.distance, 2)} <span className="text-[8px] text-muted">Å</span>
                      </span>
                    </div>
                  </td>
                </tr>
              );
            })}
            {!visible.length && (
              <tr>
                <td colSpan={4} className="px-4 py-10 text-center font-mono text-[10px] text-muted">
                  {loading ? "Computing contact geometry…" : "No contacts in this filter."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-hairline bg-canvas/60 px-3 py-2 font-mono text-[8px] text-muted">
        <span className="text-accent-strong">H-bond ≤ {fixed(thresholds?.hbond ?? 3.5, 1)} Å</span>
        <span className="text-amber">Hydrophobic ≤ {fixed(thresholds?.hydrophobic ?? 4.0, 1)} Å</span>
        <span className="text-alert">Clash &lt; {fixed(thresholds?.clash ?? 2.5, 1)} Å</span>
        <span className="ml-auto text-muted">click → cylinder + zoom</span>
      </div>
    </div>
  );
}
