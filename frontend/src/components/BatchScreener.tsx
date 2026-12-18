import { useMemo, useRef, useState } from "react";
import {
  ArrowUpDown,
  Download,
  FlaskConical,
  Loader2,
  Pin,
  Play,
  Search,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import { api, type BatchResponse, type BatchRow } from "@/lib/api";
import type { BenchAddResult } from "@/context/LabBenchContext";
import { cn, fixed, pct } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

const KINASE_BENCHMARK: { name: string; smiles: string }[] = [
  { name: "Gefitinib", smiles: "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1" },
  { name: "Erlotinib", smiles: "C#Cc1cccc(Nc2ncnc3cc(OCCOC)c(OCCOC)cc23)c1" },
  { name: "Osimertinib", smiles: "C=CC(=O)Nc1cc(Nc2nccc(-c3cn(C)c4ccccc34)n2)c(OC)cc1N(C)CCN(C)C" },
  { name: "Imatinib", smiles: "Cc1ccc(NC(=O)c2ccc(CN3CCN(C)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1" },
  { name: "Vemurafenib", smiles: "CCCS(=O)(=O)Nc1ccc(F)c(C(=O)c2c[nH]c3ncc(-c4ccc(Cl)cc4)cc23)c1F" },
  { name: "Sorafenib", smiles: "CNC(=O)c1cc(Oc2ccc(NC(=O)Nc3ccc(Cl)c(C(F)(F)F)c3)cc2)ccn1" },
  { name: "Sunitinib", smiles: "CCN(CC)CCNC(=O)c1c(C)[nH]c(/C=C2\\C(=O)Nc3ccc(F)cc32)c1C" },
  { name: "Dasatinib", smiles: "Cc1nc(Nc2ncc(C(=O)Nc3c(C)cccc3Cl)s2)cc(N2CCN(CCO)CC2)n1" },
  { name: "Lapatinib", smiles: "CS(=O)(=O)CCNCc1ccc(-c2ccc3ncnc(Nc4ccc(OCc5cccc(F)c5)c(Cl)c4)c3c2)o1" },
  { name: "Crizotinib", smiles: "C[C@@H](Oc1cc(-c2cnn(C3CCNCC3)c2)cnc1N)c1c(Cl)ccc(F)c1Cl" },
];

const COLUMNS: { key: SortKey; label: string; numeric?: boolean }[] = [
  { key: "rank", label: "#", numeric: true },
  { key: "name", label: "Molecule" },
  { key: "qed", label: "QED", numeric: true },
  { key: "mw", label: "MW", numeric: true },
  { key: "logp", label: "LogP", numeric: true },
  { key: "sa_score", label: "SA", numeric: true },
  { key: "pains_count", label: "PAINS", numeric: true },
  { key: "tox21", label: "Tox21", numeric: true },
  { key: "herg", label: "hERG", numeric: true },
  { key: "closest_fda_drug", label: "Closest FDA" },
  { key: "score", label: "Score", numeric: true },
];

type SortKey =
  | "rank"
  | "name"
  | "qed"
  | "mw"
  | "logp"
  | "sa_score"
  | "pains_count"
  | "tox21"
  | "herg"
  | "closest_fda_drug"
  | "score";

type Props = {
  onInspect?: (smiles: string, name: string) => void;
  onPin?: (row: BatchRow) => BenchAddResult | void;
  className?: string;
};

function csvCell(value: unknown): string {
  const text = value == null ? "" : String(value);
  return /[",\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
}

function downloadCsv(rows: BatchRow[]) {
  const header = [
    "rank",
    "name",
    "smiles",
    "mw",
    "logp",
    "qed",
    "sa_score",
    "pains_count",
    "brenk_count",
    "tox21",
    "herg",
    "closest_fda_drug",
    "closest_fda_tanimoto",
    "status",
    "score",
  ];
  const lines = [header.join(",")];
  for (const row of rows) {
    lines.push(
      [
        row.rank,
        row.name,
        row.smiles,
        fixed(row.mw, 2),
        fixed(row.logp, 2),
        fixed(row.qed, 4),
        row.sa_score == null ? "" : fixed(row.sa_score, 3),
        row.pains_count,
        row.brenk_count,
        row.tox21 == null ? "" : fixed(row.tox21, 4),
        row.herg == null ? "" : fixed(row.herg, 4),
        row.closest_fda_drug ?? "",
        row.closest_fda_tanimoto == null ? "" : fixed(row.closest_fda_tanimoto, 4),
        row.status,
        fixed(row.score, 4),
      ]
        .map(csvCell)
        .join(",")
    );
  }
  const blob = new Blob([lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "bioforge-batch-screen.csv";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 4000);
}

function statusTone(status: BatchRow["status"]) {
  if (status === "LEAD" || status === "VIABLE") return "safe" as const;
  if (status === "MODERATE") return "amber" as const;
  return "alert" as const;
}

export function BatchScreener({ onInspect, onPin, className }: Props) {
  const [text, setText] = useState("");
  const textRef = useRef("");
  const [data, setData] = useState<BatchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [painsOnly, setPainsOnly] = useState(false);
  const [sortKey, setSortKey] = useState<SortKey>("score");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const lines = useMemo(
    () =>
      text
        .split(/\r?\n/)
        .map((line) => line.trim())
        .filter(Boolean),
    [text]
  );

  async function run() {
    const current = textRef.current || text;
    const rows = current
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
    if (rows.length < 2) {
      setError("Paste at least two SMILES rows, one per line.");
      return;
    }
    if (rows.length > 25) {
      setError("Batch mode accepts up to 25 rows.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const theme = document.documentElement.classList.contains("dark") ? "dark" : "light";
      const response = await api.hitToLeadBatch({ smiles: rows, theme });
      setData(response);
      if (!response.rows.length) {
        setError("No valid molecules were returned. Check the rejected rows below.");
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Batch screen failed.");
    } finally {
      setLoading(false);
    }
  }

  function loadBenchmark() {
    const next = KINASE_BENCHMARK.map((entry) => entry.smiles + "," + entry.name).join("\n");
    textRef.current = next;
    setText(next);
    setError(null);
    setData(null);
  }

  function clearAll() {
    textRef.current = "";
    setText("");
    setData(null);
    setError(null);
    setPainsOnly(false);
  }

  function toggleSort(key: SortKey) {
    if (key === sortKey) {
      setSortDir((direction) => (direction === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir(key === "name" || key === "closest_fda_drug" ? "asc" : "desc");
    }
  }

  const visible = useMemo(() => {
    const rows = (data?.rows ?? []).filter((row) => !painsOnly || row.pains_count === 0);
    const copy = [...rows];
    copy.sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      if (typeof av === "number" && typeof bv === "number") {
        return sortDir === "asc" ? av - bv : bv - av;
      }
      const as = av == null ? "" : String(av);
      const bs = bv == null ? "" : String(bv);
      return sortDir === "asc" ? as.localeCompare(bs) : bs.localeCompare(as);
    });
    return copy;
  }, [data, painsOnly, sortKey, sortDir]);

  const painsFiltered = (data?.rows ?? []).length - visible.length;

  return (
    <div data-testid="batch-screener" className={cn("overflow-hidden bento-shell", className)}>
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-hairline px-4 py-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <FlaskConical className="h-4 w-4 text-accent-strong" />
            <h2 className="text-sm font-semibold tracking-tight">Batch SMILES Screener</h2>
          </div>
          <p className="mt-1 max-w-xl text-[11px] leading-5 text-muted">
            Score 2–25 molecules in parallel: QED, MW, LogP, SA, PAINS, Brenk, Tox21, hERG and the
            closest FDA-approved drug with Tanimoto similarity.
          </p>
        </div>
        <Badge tone="accent">
          <ShieldAlert className="h-3 w-3" /> {data?.library_size ?? 120} FDA references
        </Badge>
      </div>

      <div className="grid gap-0 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
        <div className="border-b border-hairline p-3 lg:border-b-0 lg:border-r">
          <div className="flex items-center justify-between gap-2">
            <label className="eyebrow">SMILES rows · one per line</label>
            <span className={cn("font-mono text-[9px]", lines.length > 25 ? "text-alert" : "text-muted")}>
              {lines.length} / 25
            </span>
          </div>
          <textarea
            data-testid="batch-input"
            value={text}
            onChange={(event) => {
              textRef.current = event.target.value;
              setText(event.target.value);
            }}
            spellCheck={false}
            placeholder={"COc1cc2ncnc(...)...,Gefitinib\nCC(=O)Oc1ccccc1C(=O)O,Aspirin"}
            className="mt-1.5 h-[190px] w-full resize-y rounded-lg border border-hairline bg-canvas/60 p-2.5 font-mono text-[10px] leading-5 text-ink placeholder:text-muted/60 focus:border-accent/50 focus:outline-none"
          />
          <div className="mt-1 font-mono text-[8px] text-muted">
            Format: SMILES or SMILES,Name. Invalid rows are rejected individually.
          </div>

          <div className="mt-3 grid grid-cols-2 gap-1.5">
            <Button
              data-testid="batch-load-kinase"
              variant="secondary"
              size="sm"
              onClick={loadBenchmark}
              className="justify-center px-2"
            >
              <SparkLine /> Load 10-Kinase Benchmark
            </Button>
            <Button data-testid="batch-run" size="sm" onClick={run} disabled={loading} className="justify-center px-2">
              {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
              {loading ? "Screening..." : "Run batch screen"}
            </Button>
            <Button variant="secondary" size="sm" onClick={clearAll} className="justify-center px-2">
              <Trash2 className="h-3.5 w-3.5" /> Clear
            </Button>
            <Button
              data-testid="batch-export"
              variant="secondary"
              size="sm"
              onClick={() => downloadCsv(visible)}
              disabled={!visible.length}
              className="justify-center px-2"
            >
              <Download className="h-3.5 w-3.5" /> Download CSV
            </Button>
          </div>

          {error && (
            <div className="mt-2 rounded-lg border border-alert/30 bg-alert/10 px-2.5 py-2 text-[10px] text-alert">
              {error}
            </div>
          )}

          {data && data.invalid.length > 0 && (
            <div tabIndex={0} role="region" aria-label="Screener log" className="mt-2 max-h-24 overflow-y-auto rounded-lg border border-amber/30 bg-amber/10 px-2.5 py-2 font-mono text-[9px] text-amber">
              {data.invalid.map((row) => (
                <div key={row.index} className="truncate" title={row.input}>
                  line {row.index + 1}: {row.error} · {row.input}
                </div>
              ))}
            </div>
          )}

          <div className="mt-3 flex items-center gap-1.5 border-t border-hairline pt-2 font-mono text-[8px] text-muted">
            <span className="h-1.5 w-1.5 rounded-full bg-safe" /> server-side RDKit · no browser WASM
          </div>
        </div>

        <div className="min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline px-3 py-2">
            <div className="flex items-center gap-2 font-mono text-[9px] text-muted">
              <Search className="h-3 w-3" />
              {data
                ? data.rows.length + " scored · " + data.invalid.length + " rejected · " + fixed(data.elapsed_ms, 0) + " ms"
                : "Awaiting batch"}
            </div>
            <button
              type="button"
              data-testid="batch-pains-filter"
              aria-pressed={painsOnly}
              onClick={() => setPainsOnly((value) => !value)}
              className={cn(
                "rounded-full border px-2.5 py-1 font-mono text-[9px] uppercase tracking-[0.12em] transition-colors",
                painsOnly
                  ? "border-safe/40 bg-safe/15 text-safe"
                  : "border-hairline bg-canvas/60 text-muted hover:text-ink"
              )}
            >
              PAINS = 0 only{painsOnly && painsFiltered > 0 ? " · " + painsFiltered + " hidden" : ""}
            </button>
          </div>

          <div className="max-h-[430px] overflow-auto" tabIndex={0} role="region" aria-label="Scrollable screener results table">
            <table className="w-full min-w-[780px] border-collapse text-left">
              <thead className="sticky top-0 z-10 bg-panel">
                <tr className="border-b border-hairline">
                  {COLUMNS.map((column) => (
                    <th key={column.key} className="px-2 py-2">
                      <button
                        type="button"
                        onClick={() => toggleSort(column.key)}
                        className="flex items-center gap-1 font-mono text-[8px] uppercase tracking-[0.14em] text-muted transition-colors hover:text-ink"
                      >
                        {column.label}
                        <ArrowUpDown className="h-2.5 w-2.5 opacity-40" />
                      </button>
                    </th>
                  ))}
                  <th className="px-2 py-2 text-right font-mono text-[8px] uppercase tracking-[0.14em] text-muted">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {visible.map((row) => (
                  <tr
                    key={row.index}
                    data-testid="batch-row"
                    className="border-b border-hairline/60 text-[10px] transition-colors hover:bg-canvas/60"
                  >
                    <td className="px-2 py-2 font-mono text-[9px] text-muted">{String(row.rank).padStart(2, "0")}</td>
                    <td className="max-w-[150px] px-2 py-2">
                      <div className="truncate font-medium text-ink" title={row.name}>
                        {row.name}
                      </div>
                      <Badge tone={statusTone(row.status)} className="mt-0.5 px-1.5 py-0 text-[7px]">
                        {row.status}
                      </Badge>
                    </td>
                    <td className="px-2 py-2 font-mono text-accent-strong">{fixed(row.qed, 3)}</td>
                    <td className="px-2 py-2 font-mono text-muted">{fixed(row.mw, 1)}</td>
                    <td className="px-2 py-2 font-mono text-muted">{fixed(row.logp, 2)}</td>
                    <td className="px-2 py-2 font-mono text-muted">{row.sa_score == null ? "--" : fixed(row.sa_score, 1)}</td>
                    <td className={cn("px-2 py-2 font-mono", row.pains_count > 0 ? "text-alert" : "text-safe")}>
                      {row.pains_count}
                    </td>
                    <td className={cn("px-2 py-2 font-mono", (row.tox21 ?? 0) > 0.5 ? "text-alert" : "text-muted")}>
                      {row.tox21 == null ? "--" : pct(row.tox21, 0)}
                    </td>
                    <td className={cn("px-2 py-2 font-mono", (row.herg ?? 0) > 0.5 ? "text-alert" : "text-muted")}>
                      {row.herg == null ? "--" : pct(row.herg, 0)}
                    </td>
                    <td className="max-w-[140px] px-2 py-2">
                      <div className="truncate text-[10px] text-ink" title={row.closest_fda_drug ?? ""}>
                        {row.closest_fda_drug ?? "--"}
                      </div>
                      <div className="font-mono text-[8px] text-muted">
                        {row.closest_fda_tanimoto == null ? "" : "T " + fixed(row.closest_fda_tanimoto, 2)}
                      </div>
                    </td>
                    <td className="px-2 py-2 font-mono font-medium text-accent-strong">{fixed(row.score, 3)}</td>
                    <td className="px-2 py-2">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          type="button"
                          data-testid="batch-inspect"
                          onClick={() => onInspect?.(row.smiles, row.name)}
                          title="Inspect in 2D workbench"
                          className="grid h-6 w-6 place-items-center rounded border border-hairline text-muted transition-colors hover:text-accent-strong"
                        >
                          <Search className="h-3 w-3" />
                        </button>
                        {onPin && (
                          <button
                            type="button"
                            data-testid="batch-pin"
                            onClick={() => onPin(row)}
                            title="Pin to Lab Bench"
                            className="grid h-6 w-6 place-items-center rounded border border-hairline text-muted transition-colors hover:text-accent-strong"
                          >
                            <Pin className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
                {!visible.length && (
                  <tr>
                    <td colSpan={COLUMNS.length + 1} className="px-3 py-10 text-center">
                      <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-muted">
                        {data ? "No rows match this filter" : "Load the benchmark or paste SMILES to begin"}
                      </div>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline px-3 py-2 font-mono text-[8px] text-muted">
            <span>{data?.source ?? "RDKit Morgan FP + ADMET + SA_Score"}</span>
            <span>{visible.length} visible rows · ranked by composite score</span>
          </div>
        </div>
      </div>
    </div>
  );
}

function SparkLine() {
  return <FlaskConical className="h-3.5 w-3.5" />;
}
