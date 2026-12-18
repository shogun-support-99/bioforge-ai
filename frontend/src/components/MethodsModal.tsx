import { useEffect, useState } from "react";
import { Cpu, Database, FlaskConical, Loader2, Play, ShieldCheck, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api, type BenchmarkResponse, type EngineInfo } from "@/lib/api";

export type MethodsTab = "methods" | "shortcuts";

type Props = {
  open: boolean;
  tab: MethodsTab;
  onClose: () => void;
  onTab: (tab: MethodsTab) => void;
  autoRunBenchmark?: boolean;
};

const DATASETS = [
  ["Tox21", "TDC 12-assay panel", "Local LightGBM + structural-alert fallback"],
  ["hERG", "TDC cardiotoxicity set", "Local LightGBM booster"],
  ["ChEMBL", "Target bioactivity", "Cached public API"],
  ["RCSB PDB", "2ITY · 4MNE · 3OG7 · 7VH8", "Bundled coordinates + contact geometry"],
  ["OpenFDA FAERS", "Adverse-event reports", "Live API, 24 h SHA-1 cache"],
  ["CPIC / CYP450", "Curated drug-gene knowledge", "Bundled JSON"],
  ["PubMed", "E-utilities abstracts", "Live E-utilities, cached per query"],
  ["ESM Atlas", "ESMFold structures", "Live NIM with labelled fallback"],
  ["RFD4-Proteina", "De novo protein design", "Live NIM, 24 h cache + reference bundle"],
  ["FDA reference", "120 approved small molecules", "Bundled canonical SMILES library"],
];

const BENCHMARKS = [
  ["Tox21 ROC-AUC", "0.818", "12-assay mean"],
  ["hERG ROC-AUC", "0.868", "LightGBM"],
  ["CVD ROC-AUC", "0.764", "synthetic cohort"],
  ["Diabetes ROC-AUC", "0.718", "synthetic cohort"],
  ["Gefitinib / 2ITY", "-7.78 kcal/mol", "Vina, rigid receptor"],
  ["T790M shift", "+0.64 kcal/mol", "weaker binding"],
];

const SHORTCUTS = [
  ["⌘K / Ctrl K", "Command palette"],
  ["⌘J / Ctrl J", "Toggle BioAgent"],
  ["⌘E / Ctrl E", "Open the dossier export"],
  ["?", "Keyboard shortcuts"],
  ["Esc", "Close any overlay"],
  ["Enter", "Send BioAgent message"],
  ["Shift + Enter", "New line in BioAgent"],
];

export function MethodsModal({ open, tab, onClose, onTab, autoRunBenchmark = false }: Props) {
  const [engine, setEngine] = useState<(EngineInfo & { ok: boolean }) | null>(null);
  const [benchmark, setBenchmark] = useState<BenchmarkResponse | null>(null);
  const [benchBusy, setBenchBusy] = useState(false);
  const [benchError, setBenchError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    api
      .systemEngine()
      .then((value) => {
        if (alive) setEngine(value);
      })
      .catch(() => {
        if (alive) setEngine(null);
      });
    return () => {
      alive = false;
    };
  }, [open]);

  async function runBenchmark() {
    setBenchBusy(true);
    setBenchError(null);
    try {
      setBenchmark(await api.systemBenchmark());
    } catch (err) {
      setBenchError(err instanceof Error ? err.message : "benchmark unavailable");
    } finally {
      setBenchBusy(false);
    }
  }

  useEffect(() => {
    if (!open || !autoRunBenchmark) return;
    void runBenchmark();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, autoRunBenchmark]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[140] grid place-items-center p-4">
      <button
        type="button"
        aria-label="Close methods"
        onClick={onClose}
        className="absolute inset-0 bg-ink/40 backdrop-blur-[2px]"
      />
      <section
        data-testid="methods-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Methods and validation"
        className="relative flex max-h-[86vh] w-[min(94vw,820px)] flex-col overflow-hidden rounded-xl border border-hairline bg-panel shadow-panel"
      >
        <header className="flex items-start justify-between gap-3 border-b border-hairline px-5 py-4">
          <div>
            <div className="eyebrow flex items-center gap-2">
              <ShieldCheck className="h-3 w-3 text-accent-strong" /> Transparency
            </div>
            <h2 className="mt-1 text-lg font-semibold tracking-tight">
              Methods, datasets & validation
            </h2>
            <p className="mt-1 max-w-xl text-[11px] leading-5 text-muted">
              Every module names its data source, model metric and live-versus-cached provenance.
            </p>
          </div>
          <button
            type="button"
            aria-label="Close methods"
            onClick={onClose}
            className="grid h-8 w-8 place-items-center rounded-md border border-hairline bg-canvas/50 text-muted transition-colors hover:text-ink"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </header>

        <div className="flex gap-1 border-b border-hairline px-4 py-2">
          {(["methods", "shortcuts"] as MethodsTab[]).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => onTab(key)}
              className={cn(
                "rounded-md px-3 py-1.5 font-mono text-[9px] uppercase tracking-[0.12em] transition-colors",
                tab === key ? "bg-accent/15 text-accent-strong" : "text-muted hover:text-ink"
              )}
            >
              {key === "methods" ? "Methods" : "Shortcuts"}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4" tabIndex={0} role="region" aria-label="Methods content">
          {tab === "methods" ? (
            <div className="space-y-5">
              <div data-testid="engine-benchmark" className="rounded-lg border border-hairline bg-canvas/40 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="eyebrow flex items-center gap-2">
                      <Cpu className="h-3 w-3 text-accent-strong" /> Compute engine
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5">
                      <Badge tone={engine?.compute_engine === "rust-pyo3" ? "safe" : "amber"}>
                        {engine?.compute_engine ?? "checking"}
                      </Badge>
                      {engine ? <span className="font-mono text-[9px] text-muted">v{engine.version} · {engine.rayon_threads} rayon threads</span> : null}
                    </div>
                    <div className="mt-1 font-mono text-[9px] text-muted">
                      {(engine?.kernels ?? []).join(" · ") || "kernel inventory"}
                    </div>
                  </div>
                  <Button type="button" size="sm" onClick={() => void runBenchmark()} disabled={benchBusy} data-testid="run-benchmark">
                    {benchBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                    Run live benchmark
                  </Button>
                </div>

                {benchmark ? (
                  <div className="mt-3 overflow-x-auto">
                    <table data-testid="benchmark-table" className="w-full min-w-[480px] text-left text-[10px]">
                      <thead>
                        <tr className="border-b border-hairline text-[8px] font-semibold uppercase tracking-[0.08em] text-muted">
                          <th className="py-1.5 pr-2">Kernel</th>
                          <th className="py-1.5 pr-2 text-right">Rust</th>
                          <th className="py-1.5 pr-2 text-right">Python</th>
                          <th className="py-1.5 text-right">Speedup</th>
                        </tr>
                      </thead>
                      <tbody>
                        {benchmark.cases.map((row) => (
                          <tr key={row.case} className="border-b border-hairline/60">
                            <td className="py-1.5 pr-2 text-ink">{row.label}</td>
                            <td className="mono-num py-1.5 pr-2 text-right text-ink">{row.rust_ms.toFixed(2)} ms</td>
                            <td className="mono-num py-1.5 pr-2 text-right text-muted">{row.python_ms.toFixed(2)} ms</td>
                            <td className="mono-num py-1.5 text-right font-semibold text-safe">{row.speedup_x == null ? "—" : row.speedup_x.toFixed(2) + "×"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <p className="mt-1.5 font-mono text-[8px] text-muted">measured {benchmark.generated_at} · zero hardcoded values</p>
                  </div>
                ) : (
                  <p className="mt-2 text-[10px] leading-5 text-muted">
                    Runs a real Rust-vs-Python timing sweep on contact scanning, 2,000-compound Tanimoto search and a 200-sequence ProtParam batch.
                  </p>
                )}
                {benchError ? <p className="mt-1.5 text-[10px] text-amber">{benchError}</p> : null}
              </div>

              <div>
                <div className="eyebrow flex items-center gap-2">
                  <Database className="h-3 w-3 text-accent-strong" /> Datasets
                </div>
                <div className="mt-2 overflow-x-auto" tabIndex={0} role="region" aria-label="Scrollable datasets table">
                  <table className="w-full min-w-[560px] text-left text-[11px]">
                    <thead>
                      <tr className="border-b border-hairline text-[9px] font-semibold uppercase tracking-[0.06em] text-muted">
                        <th className="py-2 pr-3">Dataset</th>
                        <th className="py-2 pr-3">Coverage</th>
                        <th className="py-2 pr-3">Access</th>
                      </tr>
                    </thead>
                    <tbody>
                      {DATASETS.map(([name, coverage, access]) => (
                        <tr key={name} className="border-b border-hairline/60">
                          <td className="py-2 pr-3 font-medium text-ink">{name}</td>
                          <td className="py-2 pr-3 text-muted">{coverage}</td>
                          <td className="py-2 pr-3 font-mono text-[9px] text-muted">{access}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div>
                <div className="eyebrow flex items-center gap-2">
                  <FlaskConical className="h-3 w-3 text-accent-strong" /> Verified benchmarks
                </div>
                <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {BENCHMARKS.map(([label, value, note]) => (
                    <div key={label} className="rounded-lg border border-hairline bg-canvas/50 px-3 py-2">
                      <div className="text-[9px] font-semibold uppercase tracking-[0.06em] text-muted">{label}</div>
                      <div className="mt-1 font-mono text-sm font-semibold text-ink">{value}</div>
                      <div className="text-[9px] text-muted">{note}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <div className="eyebrow">Provenance</div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <Badge tone="safe">Live NIM / OpenFDA</Badge>
                  <Badge tone="accent">24 h SHA-1 cache</Badge>
                  <Badge tone="amber">Labelled reference fallback</Badge>
                  <Badge tone="neutral">Bundled public data</Badge>
                </div>
                <p className="mt-2 text-[10px] leading-5 text-muted">
                  Live and cached results are labelled separately in every panel. When a hosted
                  model is unavailable, the UI switches to a real cached reference and says so.
                </p>
              </div>

              <p className="rounded-lg border border-hairline bg-canvas/40 px-3 py-2 text-[10px] leading-5 text-muted">
                Research and educational demo only. Docking scores, ADMET probabilities and risk
                estimates are computational hypotheses, not assay results or medical advice.
              </p>
            </div>
          ) : (
            <div>
              <div className="eyebrow">Keyboard shortcuts</div>
              <div className="mt-2 divide-y divide-hairline rounded-lg border border-hairline">
                {SHORTCUTS.map(([keys, action]) => (
                  <div key={keys} className="flex items-center justify-between gap-3 px-3 py-2">
                    <span className="text-[11px] text-ink">{action}</span>
                    <kbd className="rounded border border-hairline bg-canvas px-2 py-0.5 font-mono text-[9px] text-muted">
                      {keys}
                    </kbd>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
