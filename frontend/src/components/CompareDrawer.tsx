import { useEffect, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowUpRight, Download, Pin, Trash2, X } from "lucide-react";
import { cn, fixed, pct } from "@/lib/utils";
import { BENCH_LIMIT, useLabBench, type BenchEntry } from "@/context/LabBenchContext";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

type Props = {
  open: boolean;
  onClose: () => void;
};

type MetricKey = "qed" | "sa" | "pains" | "tox21" | "herg" | "tanimoto";

const METRICS: {
  key: string;
  label: string;
  best?: MetricKey;
  get: (entry: BenchEntry) => string;
  title?: string;
}[] = [
  { key: "qed", label: "QED", best: "qed", get: (entry) => fixed(entry.qed, 3), title: "Higher is better" },
  { key: "mw", label: "MW", get: (entry) => fixed(entry.mw, 1) },
  { key: "logp", label: "LogP", get: (entry) => fixed(entry.logp, 2) },
  { key: "sa", label: "SA score", best: "sa", get: (entry) => fixed(entry.sa_score, 2), title: "Lower is better" },
  { key: "pains", label: "PAINS", best: "pains", get: (entry) => (entry.pains_count == null ? "--" : String(entry.pains_count)), title: "0 is best" },
  { key: "brenk", label: "Brenk", get: (entry) => (entry.brenk_count == null ? "--" : String(entry.brenk_count)) },
  { key: "tox21", label: "Tox21", best: "tox21", get: (entry) => pct(entry.tox21, 1), title: "Lower is better" },
  { key: "herg", label: "hERG", best: "herg", get: (entry) => pct(entry.herg, 1), title: "Lower is better" },
  {
    key: "fda",
    label: "Closest FDA",
    best: "tanimoto",
    get: (entry) =>
      entry.closest_fda_drug
        ? entry.closest_fda_drug + (entry.closest_fda_tanimoto == null ? "" : " · T " + fixed(entry.closest_fda_tanimoto, 2))
        : "--",
    title: "Highest Tanimoto is best",
  },
];

function numbers(values: (number | null | undefined)[]): number[] {
  return values.filter((value): value is number => typeof value === "number" && Number.isFinite(value));
}

function csvCell(value: unknown): string {
  const text = value == null ? "" : String(value);
  return /[",\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
}

function exportComparison(entries: BenchEntry[]) {
  const names = entries.map((entry) => entry.name);
  const rows: (string | number | null | undefined)[][] = [
    ["BioForge AI · Lab Bench comparison"],
    ["Pinned molecules", entries.length + " / " + BENCH_LIMIT],
    ["Exported", new Date().toISOString()],
    [],
    ["Metric", ...names],
    ["Name", ...names],
    ["SMILES", ...entries.map((entry) => entry.smiles)],
    ["QED", ...entries.map((entry) => entry.qed)],
    ["MW", ...entries.map((entry) => entry.mw)],
    ["LogP", ...entries.map((entry) => entry.logp)],
    ["SA score", ...entries.map((entry) => entry.sa_score)],
    ["PAINS", ...entries.map((entry) => entry.pains_count)],
    ["Brenk", ...entries.map((entry) => entry.brenk_count)],
    ["Tox21", ...entries.map((entry) => entry.tox21)],
    ["hERG", ...entries.map((entry) => entry.herg)],
    ["Closest FDA drug", ...entries.map((entry) => entry.closest_fda_drug)],
    ["Closest FDA Tanimoto", ...entries.map((entry) => entry.closest_fda_tanimoto)],
    ["Best values are highlighted in the compare drawer."],
  ];
  const text = rows.map((row) => row.map(csvCell).join(",")).join("\n") + "\n";
  const blob = new Blob([text], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "bioforge-bench-comparison.csv";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 4000);
}

export function CompareDrawer({ open, onClose }: Props) {
  const navigate = useNavigate();
  const { entries, count, removeEntry, clear } = useLabBench();

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const best = useMemo(() => {
    const qed = numbers(entries.map((entry) => entry.qed));
    const sa = numbers(entries.map((entry) => entry.sa_score));
    const tox = numbers(entries.map((entry) => entry.tox21));
    const herg = numbers(entries.map((entry) => entry.herg));
    const tanimoto = numbers(entries.map((entry) => entry.closest_fda_tanimoto));
    return {
      qed: qed.length ? Math.max(...qed) : null,
      sa: sa.length ? Math.min(...sa) : null,
      tox21: tox.length ? Math.min(...tox) : null,
      herg: herg.length ? Math.min(...herg) : null,
      tanimoto: tanimoto.length ? Math.max(...tanimoto) : null,
    };
  }, [entries]);

  function isBest(metric: MetricKey, entry: BenchEntry): boolean {
    if (metric === "pains") return entry.pains_count === 0;
    if (metric === "qed") return best.qed != null && entry.qed === best.qed;
    if (metric === "sa") return best.sa != null && entry.sa_score === best.sa;
    if (metric === "tox21") return best.tox21 != null && entry.tox21 === best.tox21;
    if (metric === "herg") return best.herg != null && entry.herg === best.herg;
    if (metric === "tanimoto")
      return best.tanimoto != null && entry.closest_fda_tanimoto === best.tanimoto;
    return false;
  }

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[90] flex justify-end">
      <button
        type="button"
        aria-label="Close compare drawer"
        onClick={onClose}
        className="absolute inset-0 bg-ink/30 backdrop-blur-[2px]"
      />
      <section
        data-testid="compare-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Lab Bench comparison"
        className="relative flex h-full w-[min(980px,96vw)] flex-col border-l border-hairline bg-panel shadow-2xl"
      >
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-hairline px-4 py-3">
          <div>
            <div className="flex items-center gap-2">
              <Pin className="h-4 w-4 text-accent-strong" />
              <h2 className="text-sm font-semibold tracking-tight">Lab Bench · Compare Candidates</h2>
              <Badge tone="accent">
                {count} / {BENCH_LIMIT}
              </Badge>
            </div>
            <p className="mt-1 max-w-xl text-xs leading-5 text-muted">
              Pinned molecules persist in this browser. Best QED, SA score, Tox21, hERG and PAINS = 0
              are highlighted in emerald.
            </p>
          </div>
          <div className="flex items-center gap-1.5">
            <Button
              data-testid="compare-export"
              variant="secondary"
              size="sm"
              onClick={() => exportComparison(entries)}
              disabled={!entries.length}
            >
              <Download className="h-3.5 w-3.5" /> Export Comparison CSV
            </Button>
            <Button variant="secondary" size="sm" onClick={clear} disabled={!entries.length}>
              <Trash2 className="h-3.5 w-3.5" /> Clear
            </Button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close compare drawer"
              className="grid h-8 w-8 place-items-center rounded-md border border-hairline bg-canvas/50 text-muted transition-colors hover:text-ink"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </header>

        {entries.length === 0 ? (
          <div className="grid flex-1 place-items-center p-8">
            <div className="max-w-sm text-center">
              <div className="mx-auto grid h-10 w-10 place-items-center rounded-full border border-hairline bg-canvas/60">
                <Pin className="h-4 w-4 text-muted" />
              </div>
              <h3 className="mt-3 text-sm font-semibold">No pinned molecules yet</h3>
              <p className="mt-1 text-[11px] leading-5 text-muted">
                Pin a lead from Hit-to-Lead or a batch row. The bench keeps up to five candidates,
                deduplicated by canonical SMILES.
              </p>
              <Button
                className="mt-4"
                size="sm"
                onClick={() => {
                  navigate("/studio/hit-to-lead");
                  onClose();
                }}
              >
                Open Hit-to-Lead <ArrowUpRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex-1 overflow-auto" tabIndex={0} role="region" aria-label="Scrollable comparison table">
            <table className="w-full min-w-[720px] border-collapse text-left">
              <thead className="sticky top-0 z-10 bg-panel">
                <tr className="border-b border-hairline">
                  <th className="w-28 px-3 py-2 text-[9px] font-semibold uppercase tracking-[0.06em] text-muted">
                    Metric
                  </th>
                  {entries.map((entry) => (
                    <th key={entry.smiles} className="min-w-[150px] px-3 py-2 align-top">
                      <div className="flex items-start justify-between gap-1.5">
                        <div className="min-w-0">
                          <div className="truncate text-[11px] font-semibold text-ink" title={entry.name}>
                            {entry.name}
                          </div>
                          <div className="truncate font-mono text-[8px] text-muted" title={entry.smiles}>
                            {entry.transform ?? "pinned lead"}
                          </div>
                        </div>
                        <div className="flex shrink-0 items-center gap-1">
                          <button
                            type="button"
                            data-testid="compare-load"
                            onClick={() => {
                              navigate(
                                "/studio/hit-to-lead?smiles=" +
                                  encodeURIComponent(entry.smiles) +
                                  "&name=" +
                                  encodeURIComponent(entry.name)
                              );
                              onClose();
                            }}
                            title="Load in Workbench"
                            className="grid h-6 w-6 place-items-center rounded border border-hairline text-muted transition-colors hover:text-accent-strong"
                          >
                            <ArrowUpRight className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            data-testid="compare-remove"
                            onClick={() => removeEntry(entry.smiles)}
                            title="Remove from bench"
                            className="grid h-6 w-6 place-items-center rounded border border-hairline text-muted transition-colors hover:text-alert"
                          >
                            <X className="h-3 w-3" />
                          </button>
                        </div>
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {METRICS.map((metric) => (
                  <tr key={metric.key} className="border-b border-hairline/60">
                    <th
                      className="px-3 py-2 text-left text-[10px] font-semibold text-muted"
                      title={metric.title}
                    >
                      {metric.label}
                    </th>
                    {entries.map((entry) => {
                      const highlighted = metric.best ? isBest(metric.best, entry) : false;
                      return (
                        <td
                          key={metric.key + entry.smiles}
                          className={cn(
                            "px-3 py-2 font-mono text-[11px] text-ink",
                            highlighted && "bg-emerald-500/10 font-semibold text-safe"
                          )}
                        >
                          {metric.get(entry)}
                        </td>
                      );
                    })}
                  </tr>
                ))}
                <tr className="border-b border-hairline/60">
                  <th className="px-3 py-2 text-left text-[10px] font-semibold text-muted">
                    SMILES
                  </th>
                  {entries.map((entry) => (
                    <td key={"smiles" + entry.smiles} className="max-w-[220px] px-3 py-2">
                      <div className="truncate font-mono text-[9px] text-muted" title={entry.smiles}>
                        {entry.smiles}
                      </div>
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        )}

        <footer className="border-t border-hairline px-4 py-2 text-[10px] text-muted">
          Drug-likeness comparison only · computational hypotheses, not assay results.
        </footer>
      </section>
    </div>
  );
}
