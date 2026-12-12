import {
  AlertTriangle,
  Atom,
  ChevronDown,
  Copy,
  Loader2,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import { cn, fixed, pct } from "@/lib/utils";
import { Input } from "@/components/ui/input";
import type { HitInspectResponse, HitInspectRGroup } from "@/lib/api";
import { Badge } from "@/components/ui/badge";

type Props = {
  data: HitInspectResponse | null;
  loading: boolean;
  error?: string | null;
  activeTransform?: string | null;
  onTransform: (group: HitInspectRGroup) => void;
  onReset: () => void;
  onCopy?: () => void;
  className?: string;
  editHistory?: { smiles: string; label: string; qedDelta: number; logpDelta: number; saDelta: number }[];
  smilesInput?: string;
  setSmilesInput?: (value: string) => void;
  smilesError?: string | null;
  onSmilesSubmit?: (e: React.FormEvent) => void;
  onRGroupChip?: (transform: string, label: string) => void;
  rGroupChips?: { key: string; label: string; transform: string }[];
  onRevertHistory?: (smiles: string, label: string) => void;
};

function toneFor(status: string | undefined) {
  if (status === "LEAD" || status === "VIABLE") return "safe" as const;
  if (status === "MODERATE") return "amber" as const;
  return "alert" as const;
}

function metricTone(ok: boolean, warn = false) {
  if (ok) return "text-safe";
  return warn ? "text-amber" : "text-alert";
}

export function Mol2DCard({
  data,
  loading,
  error = null,
  activeTransform = null,
  onTransform,
  onReset,
  onCopy,
  className,
  editHistory = [],
  smilesInput,
  setSmilesInput,
  smilesError,
  onSmilesSubmit,
  onRGroupChip,
  rGroupChips = [],
  onRevertHistory,
}: Props) {
  const props = data?.properties;
  const pains = data?.pains ?? [];
  const brenk = data?.brenk ?? [];
  const sa = data?.sa_score;
  const saTone = sa == null ? "text-muted" : sa <= 4 ? "text-safe" : sa <= 6 ? "text-amber" : "text-alert";
  const status = data?.status;

  return (
    <div className={cn("overflow-hidden bento-shell", className)}>
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-hairline px-4 py-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <Atom className="h-4 w-4 text-accent-strong" />
            <h2 className="truncate text-sm font-semibold tracking-tight">
              Live R-Group Workbench
              {data?.name ? <span className="text-muted"> · {data.name}</span> : null}
            </h2>
          </div>
          <div className="mt-1 font-mono text-[9px] uppercase tracking-[0.18em] text-muted">
            Chemical workspace · portrait + liability pass
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone="accent">
            <Zap className="h-3 w-3" /> RDKit 2D · server SVG
          </Badge>
          {status && <Badge tone={toneFor(status)}>{status}</Badge>}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1 border-b border-hairline bg-canvas/60 px-3 py-2">
        <form onSubmit={onSmilesSubmit} className="flex flex-1 items-center gap-1.5 min-w-0">
          <Input
            value={smilesInput}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) => setSmilesInput?.(e.target.value)}
            onBlur={onSmilesSubmit}
            placeholder="Enter SMILES and press Enter"
            className="flex-1 min-w-0"
          />
          <button
            type="submit"
            disabled={loading || !smilesInput?.trim()}
            className="flex items-center gap-1 rounded-md border border-accent/25 bg-accent/10 px-2.5 py-1.5 font-mono text-[9px] uppercase tracking-[0.12em] text-accent-strong transition-colors hover:bg-accent/10 disabled:opacity-40"
          >
            <Sparkles className="h-3 w-3" />
            Inspect
          </button>
          {smilesError && <span className="text-[9px] text-alert">{smilesError}</span>}
        </form>
        <div className="flex items-center gap-1 border-l border-hairline pl-2 ml-1">
          <span className="rounded-md border border-accent/25 bg-accent/10 px-2 py-1 font-mono text-[9px] uppercase tracking-[0.12em] text-accent-strong">
            2D editor
          </span>
          <span className="rounded-md border border-hairline px-2 py-1 font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
            R-vector [R1]
          </span>
        </div>
        <div className="ml-auto flex items-center gap-1.5">
          {onCopy && (
            <button
              type="button"
              onClick={onCopy}
              disabled={!data}
              className="rounded-md border border-hairline px-2 py-1 font-mono text-[9px] uppercase tracking-[0.12em] text-muted transition-colors hover:border-hairline-hover hover:text-ink disabled:opacity-40"
            >
              <Copy className="mr-1 inline h-3 w-3" /> SMILES
            </button>
          )}
          <button
            type="button"
            onClick={onReset}
            disabled={!data || loading}
            className="rounded-md border border-hairline px-2 py-1 font-mono text-[9px] uppercase tracking-[0.12em] text-muted transition-colors hover:border-hairline-hover hover:text-ink disabled:opacity-40"
          >
            <RotateCcw className="mr-1 inline h-3 w-3" /> Reset
          </button>
        </div>
      </div>

      {smilesError && (
        <div className="border-t border-alert/30 bg-alert/10 px-3 py-1.5">
          <p className="text-[10px] text-alert">{smilesError}</p>
        </div>
      )}

      <div className="relative m-3 h-[350px] overflow-hidden rounded-2xl border border-hairline bg-canvas fui-grid-lg">
        {data && (
          <div
            className="absolute inset-0 flex items-center justify-center p-4 [&_svg]:h-full [&_svg]:w-full [&_svg]:overflow-visible"
            role="img"
            aria-label={`2D structure of ${data.name}`}
            dangerouslySetInnerHTML={{ __html: data.svg }}
          />
        )}

        <div className="pointer-events-none absolute left-3 top-3 rounded-md border border-hairline bg-canvas/85 px-2 py-1 font-mono text-[9px] uppercase tracking-[0.16em] text-muted backdrop-blur">
          <span className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full bg-accent/80" />
          Server SVG · {data ? Math.ceil(data.svg_bytes / 1024) : "--"} KB
        </div>
        <div className="pointer-events-none absolute right-3 top-3 rounded-md border border-accent/25 bg-canvas/85 px-2 py-1 font-mono text-[9px] uppercase tracking-[0.16em] text-accent-strong backdrop-blur">
          R1 vector
        </div>
        <div className="pointer-events-none absolute inset-x-3 bottom-3 flex items-end justify-between gap-2 font-mono text-[9px] text-muted">
          <span>{data?.server ?? "FastAPI · RDKit"}</span>
          <span>{data ? data.elapsed_ms + " ms round-trip" : ""}</span>
        </div>

        {(loading || error) && (
          <div className="absolute inset-0 grid place-items-center bg-canvas/70 backdrop-blur-[2px]">
            {error ? (
              <div className="max-w-sm rounded-lg border border-alert/30 bg-alert/10 px-4 py-3 text-center text-xs text-alert">
                {error}
              </div>
            ) : (
              <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.2em] text-muted">
                <Loader2 className="h-4 w-4 animate-spin text-accent-strong" /> Recomputing SVG
              </div>
            )}
          </div>
        )}
      </div>

      {/* Edit History Strip */}
      {editHistory.length > 0 && (
        <div className="border-t border-hairline bg-canvas/40 px-3 py-2">
          <div className="flex items-center justify-between gap-2 mb-1.5">
            <span className="eyebrow">Edit history</span>
            <span className="font-mono text-[9px] text-muted">click to revert</span>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {editHistory.slice(0, 8).map((entry, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => {
                  if (entry.smiles) onRevertHistory?.(entry.smiles, entry.label);
                }}
                className="flex items-center gap-1 rounded border border-hairline bg-canvas/60 px-1.5 py-0.5 font-mono text-[9px] text-muted hover:border-accent/40 hover:text-accent-strong transition-colors"
                title={`QED ${entry.qedDelta >= 0 ? "+" : ""}${fixed(entry.qedDelta, 3)} · LogP ${entry.logpDelta >= 0 ? "+" : ""}${fixed(entry.logpDelta, 2)} · SA ${entry.saDelta >= 0 ? "+" : ""}${fixed(entry.saDelta, 1)}`}
              >
                <span className="text-[10px]">{entry.label}</span>
                <span className="flex items-center gap-0.5 text-[9px]">
                  <span className={cn("text-[9px]", entry.qedDelta >= 0 ? "text-safe" : "text-alert")}>
                    QED ${entry.qedDelta >= 0 ? "+" : ""}${fixed(entry.qedDelta, 3)}
                  </span>
                  <span className={cn("text-[9px]", entry.logpDelta >= 0 ? "text-safe" : "text-alert")}>
                    LogP ${entry.logpDelta >= 0 ? "+" : ""}${fixed(entry.logpDelta, 2)}
                  </span>
                  <span className={cn("text-[9px]", entry.saDelta >= 0 ? "text-safe" : "text-alert")}>
                    SA ${entry.saDelta >= 0 ? "+" : ""}${fixed(entry.saDelta, 1)}
                  </span>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="relative m-3 h-[350px] overflow-hidden rounded-2xl border border-hairline bg-canvas fui-grid-lg">
        {data && (
          <div
            className="absolute inset-0 flex items-center justify-center p-4 [&_svg]:h-full [&_svg]:w-full [&_svg]:overflow-visible"
            role="img"
            aria-label={`2D structure of ${data.name}`}
            dangerouslySetInnerHTML={{ __html: data.svg }}
          />
        )}

        <div className="pointer-events-none absolute left-3 top-3 rounded-md border border-hairline bg-canvas/85 px-2 py-1 font-mono text-[9px] uppercase tracking-[0.16em] text-muted backdrop-blur">
          <span className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full bg-accent/80" />
          Server SVG · {data ? Math.ceil(data.svg_bytes / 1024) : "--"} KB
        </div>
        <div className="pointer-events-none absolute right-3 top-3 rounded-md border border-accent/25 bg-canvas/85 px-2 py-1 font-mono text-[9px] uppercase tracking-[0.16em] text-accent-strong backdrop-blur">
          R1 vector
        </div>
        <div className="pointer-events-none absolute inset-x-3 bottom-3 flex items-end justify-between gap-2 font-mono text-[9px] text-muted">
          <span>{data?.server ?? "FastAPI · RDKit"}</span>
          <span>{data ? data.elapsed_ms + " ms round-trip" : ""}</span>
        </div>

        {(loading || error) && (
          <div className="absolute inset-0 grid place-items-center bg-canvas/70 backdrop-blur-[2px]">
            {error ? (
              <div className="max-w-sm rounded-lg border border-alert/30 bg-alert/10 px-4 py-3 text-center text-xs text-alert">
                {error}
              </div>
            ) : (
              <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.2em] text-muted">
                <Loader2 className="h-4 w-4 animate-spin text-accent-strong" /> Recomputing SVG
              </div>
            )}
          </div>
        )}
      </div>

      <div className="border-t border-hairline p-3">
        <div className="flex items-center justify-between gap-2 mb-2">
          <span className="eyebrow">Quick R-group modifiers</span>
          <span className="font-mono text-[9px] text-muted">click to apply · rescored server-side</span>
        </div>
        <div className="mt-2 grid grid-cols-3 gap-1.5 sm:grid-cols-5 xl:grid-cols-9">
          {rGroupChips.map((chip) => (
            <button
              key={chip.key}
              type="button"
              onClick={() => onRGroupChip?.(chip.transform, chip.label)}
              disabled={loading}
              className={cn(
                "rounded-md border px-2 py-1.5 font-mono text-[11px] transition-colors disabled:cursor-not-allowed disabled:opacity-35",
                activeTransform === chip.key
                  ? "border-accent/50 bg-accent/15 text-accent-strong"
                  : "border-hairline bg-canvas/60 text-muted hover:border-hairline-hover hover:text-ink"
              )}
            >
              {chip.label}
            </button>
          ))}
          {!data && <span className="col-span-full font-mono text-[9px] text-muted text-center">loading modifiers…</span>}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2 border-t border-hairline p-3 sm:grid-cols-4">
        <div className="rounded-lg border border-safe/25 bg-safe/[0.07] px-2.5 py-2">
          <div className="font-mono text-[9px] uppercase tracking-[0.14em] text-safe">PAINS</div>
          <div className={cn("mt-1 flex items-center gap-1.5 text-xs font-medium", metricTone(pains.length === 0))}>
            {pains.length === 0 ? <ShieldCheck className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />}
            {pains.length === 0 ? "0 alerts" : pains.length + (pains.length === 1 ? " alert" : " alerts")}
          </div>
        </div>
        <div className="rounded-lg border border-amber/25 bg-amber/[0.07] px-2.5 py-2">
          <div className="font-mono text-[9px] uppercase tracking-[0.14em] text-amber">Brenk</div>
          <div className={cn("mt-1 flex items-center gap-1.5 text-xs font-medium", metricTone(brenk.length === 0, brenk.length > 0))}>
            {brenk.length === 0 ? <ShieldCheck className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />}
            {brenk.length === 0 ? "Clean" : brenk.length + (brenk.length === 1 ? " alert" : " alerts")}
          </div>
        </div>
        <div className="rounded-lg border border-accent/25 bg-accent/[0.07] px-2.5 py-2">
          <div className="font-mono text-[9px] uppercase tracking-[0.14em] text-accent-strong">SA score</div>
          <div className={cn("mt-1 text-xs font-medium", saTone)}>
            {sa == null ? "--" : fixed(sa, 1)}
            <span className="ml-1 font-mono text-[9px] text-muted">/ 10</span>
          </div>
        </div>
        <div className="rounded-lg border border-violet/25 bg-violet/[0.07] px-2.5 py-2">
          <div className="font-mono text-[9px] uppercase tracking-[0.14em] text-accent-strong">QED</div>
          <div className="mt-1 flex items-center gap-1.5 text-xs font-medium text-accent-strong">
            <Sparkles className="h-3.5 w-3.5" />
            {props ? fixed(props.qed, 2) : "--"}
          </div>
        </div>
      </div>

      {(pains.length > 0 || brenk.length > 0) && (
        <div className="flex flex-wrap gap-1.5 border-t border-hairline px-3 py-2">
          {[...pains, ...brenk].slice(0, 5).map((alert) => (
            <span
              key={alert.catalog + alert.name}
              className="rounded border border-amber/25 bg-amber/[0.06] px-1.5 py-0.5 font-mono text-[9px] text-amber"
            >
              {alert.catalog} · {alert.name.replace(/_/g, " ")}
            </span>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-hairline bg-canvas/60 px-3 py-2 font-mono text-[9px] text-muted">
        <span>MW <span className="text-ink">{props ? fixed(props.mw, 2) : "--"}</span> g/mol</span>
        <span>cLogP <span className="text-ink">{props ? fixed(props.logp, 2) : "--"}</span></span>
        <span>TPSA <span className="text-ink">{props ? fixed(props.tpsa, 1) : "--"}</span> Å²</span>
        <span>HBD <span className="text-ink">{props?.hbd ?? "--"}</span></span>
        <span>HBA <span className="text-ink">{props?.hba ?? "--"}</span></span>
        <span>Fsp³ <span className="text-ink">{props ? fixed(props.fsp3, 2) : "--"}</span></span>
        <span className={cn("ml-auto", (data?.admet.tox21 ?? 0) > 0.5 ? "text-alert" : "text-safe")}>
          Tox21 {pct(data?.admet.tox21, 0)}
        </span>
        <span className={cn((data?.admet.herg ?? 0) > 0.5 ? "text-alert" : "text-safe")}>
          hERG {pct(data?.admet.herg, 0)}
        </span>
      </div>
    </div>
  );
}
