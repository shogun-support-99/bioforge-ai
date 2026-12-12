import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Dna,
  Info,
  Loader2,
  Pill,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  X,
  type LucideIcon,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  api,
  type FaersResult,
  type LLMResult,
  type SafetyCell,
  type SafetyConflict,
  type SafetyInteractions,
  type SafetyPgxAlert,
  type SafetyPreset,
  type SafetyPresetsResponse,
} from "@/lib/api";
import { DossierExport } from "@/components/DossierExport";
import { cn, fixed } from "@/lib/utils";
import { usePublishAgentContext } from "@/lib/agentContext";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const nf = new Intl.NumberFormat("en-US");

const SEVERITY_CELL: Record<string, string> = {
  high: "border-alert/40 bg-alert/15 text-alert",
  moderate: "border-amber/40 bg-amber/15 text-amber",
  low: "border-accent/30 bg-accent/10 text-accent-strong",
  none: "border-hairline/70 bg-canvas/40 text-muted",
};

const TONE_TEXT: Record<string, string> = {
  accent: "text-accent-strong",
  safe: "text-safe",
  amber: "text-amber",
  alert: "text-alert",
};

type Tone = "accent" | "safe" | "amber" | "alert";

function titleCase(value: string) {
  return value
    .toLowerCase()
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

type TooltipRow = { full: string; prr: number; count: number; pct: number | null };

function PrrTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { payload?: TooltipRow }[];
}) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="rounded-lg border border-hairline bg-panel px-3 py-2 shadow-panel">
      <div className="text-[11px] font-medium text-ink">{titleCase(row.full)}</div>
      <div className="mt-1 font-mono text-[9px] uppercase tracking-[0.1em] text-muted">
        PRR {fixed(row.prr, 2)} · {nf.format(row.count)} reports
        {row.pct != null ? " · " + fixed(row.pct, 1) + "% of drug reports" : ""}
      </div>
    </div>
  );
}

function Kpi({
  label,
  value,
  unit,
  sub,
  tone,
  icon: Icon,
}: {
  label: string;
  value: string;
  unit?: string;
  sub: string;
  tone: Tone;
  icon: LucideIcon;
}) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between gap-2">
          <span className="eyebrow">{label}</span>
          <Icon className={cn("h-3.5 w-3.5 shrink-0", TONE_TEXT[tone])} />
        </div>
        <div className="mt-2 flex items-baseline gap-1.5">
          <span
            className={cn(
              "truncate font-semibold tracking-tight mono-num",
              value.length > 14 ? "text-base" : "text-2xl",
              TONE_TEXT[tone]
            )}
            title={value}
          >
            {value}
          </span>
          {unit && <span className="shrink-0 font-mono text-[10px] text-muted">{unit}</span>}
        </div>
        <div className="mt-1 truncate text-[10px] text-muted" title={sub}>
          {sub}
        </div>
      </CardContent>
    </Card>
  );
}

function MatrixCell({ cell }: { cell: SafetyCell }) {
  return (
    <div
      title={cell.label + " — " + cell.detail}
      className={cn(
        "flex h-8 w-full cursor-help items-center justify-center rounded-md border font-mono text-[8px] tracking-[0.08em]",
        SEVERITY_CELL[cell.severity]
      )}
    >
      {cell.severity === "none" ? "—" : cell.short}
    </div>
  );
}

function PgxCard({ alert }: { alert: SafetyPgxAlert }) {
  return (
    <div className="rounded-lg border border-hairline bg-canvas/60 p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
            {alert.gene}
          </div>
          <div className="mt-0.5 truncate text-xs font-semibold text-ink" title={alert.title}>
            {alert.title}
          </div>
        </div>
        <Badge tone={alert.cpic_level === "A" ? "alert" : "amber"} className="shrink-0">
          CPIC {alert.cpic_level}
        </Badge>
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5 font-mono text-[9px] text-muted">
        <span className="rounded border border-hairline bg-canvas/60 px-1.5 py-0.5">
          {alert.drug}
        </span>
        <span className="rounded border border-hairline bg-canvas/60 px-1.5 py-0.5">
          {alert.genotype}
        </span>
        <span className="rounded border border-hairline bg-canvas/60 px-1.5 py-0.5">
          {alert.phenotype}
        </span>
      </div>
      <p className="mt-2 text-[11px] leading-5 text-muted">{alert.recommendation}</p>
      <div className="mt-2 font-mono text-[8px] uppercase tracking-[0.14em] text-muted">
        {alert.source}
      </div>
    </div>
  );
}

function ConflictRow({ conflict }: { conflict: SafetyConflict }) {
  return (
    <div className="rounded-lg border border-hairline bg-canvas/60 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={cn(
            "h-1.5 w-1.5 shrink-0 rounded-full",
            conflict.severity === "high" ? "bg-alert" : "bg-amber"
          )}
        />
        <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-muted">
          {conflict.enzyme}
        </span>
        <span className="text-[11px] font-medium text-ink">
          {conflict.perpetrator} → {conflict.victim}
        </span>
        <Badge
          tone={conflict.severity === "high" ? "alert" : "amber"}
          className="ml-auto shrink-0"
        >
          {conflict.severity}
        </Badge>
      </div>
      <p className="mt-1.5 text-[11px] leading-5 text-muted">{conflict.mechanism}</p>
      <p className="mt-1 text-[11px] leading-5 text-muted">{conflict.recommendation}</p>
    </div>
  );
}

export function DrugSafetyPage() {
  const location = useLocation();
  const [presets, setPresets] = useState<SafetyPresetsResponse | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [activePreset, setActivePreset] = useState<string | null>(null);
  const [faers, setFaers] = useState<FaersResult | null>(null);
  const [interaction, setInteraction] = useState<SafetyInteractions | null>(null);
  const [brief, setBrief] = useState<LLMResult | null>(null);
  const [loadingPresets, setLoadingPresets] = useState(true);
  const [faersLoading, setFaersLoading] = useState(false);
  const [interactionLoading, setInteractionLoading] = useState(false);
  const [briefLoading, setBriefLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const interactionSeq = useRef(0);
  const faersSeq = useRef(0);

  useEffect(() => {
    let alive = true;
    setLoadingPresets(true);
    api
      .safetyPresets()
      .then((data) => {
        if (!alive) return;
        setPresets(data);
        const params = new URLSearchParams(location.search);
        const single = params.get("drug");
        if (single && single.trim()) {
          setSelected([single.trim().slice(0, 80)]);
          setActivePreset(null);
          return;
        }
        const requested = params.get("drugs");
        if (requested) {
          const names = requested
            .split(",")
            .map((name) => name.trim())
            .filter(Boolean)
            .slice(0, 6);
          if (names.length >= 2) {
            setSelected(names);
            setActivePreset(null);
            return;
          }
        }
        const wanted = params.get("preset");
        const preset = data.presets.find((item) => item.id === wanted) ?? data.presets[0];
        if (preset) {
          setSelected(preset.drugs);
          setActivePreset(preset.id);
        }
      })
      .catch((exc) => {
        if (alive) setError(exc instanceof Error ? exc.message : "Could not load safety presets.");
      })
      .finally(() => {
        if (alive) setLoadingPresets(false);
      });
    return () => {
      alive = false;
    };
  }, [location.search]);

  const target = selected[0];

  usePublishAgentContext(
    {
      route: location.pathname,
      active_drugs: selected,
      active_drug: selected[0],
      active_name: activePreset ?? selected[0],
    },
    [location.pathname, selected, activePreset]
  );

  useEffect(() => {
    if (!target) {
      setFaers(null);
      return;
    }
    const seq = ++faersSeq.current;
    setFaersLoading(true);
    api
      .safetyFaers(target)
      .then((data) => {
        if (seq === faersSeq.current) setFaers(data);
      })
      .catch((exc) => {
        if (seq === faersSeq.current) {
          setError(exc instanceof Error ? exc.message : "OpenFDA request failed.");
        }
      })
      .finally(() => {
        if (seq === faersSeq.current) setFaersLoading(false);
      });
  }, [target, refreshKey]);

  useEffect(() => {
    if (selected.length < 2) {
      setInteraction(null);
      return;
    }
    const seq = ++interactionSeq.current;
    setInteractionLoading(true);
    setError(null);
    const timer = window.setTimeout(() => {
      api
        .safetyInteractions({ drugs: selected })
        .then((data) => {
          if (seq === interactionSeq.current) setInteraction(data);
        })
        .catch((exc) => {
          if (seq === interactionSeq.current) {
            setError(exc instanceof Error ? exc.message : "Interaction check failed.");
          }
        })
        .finally(() => {
          if (seq === interactionSeq.current) setInteractionLoading(false);
        });
    }, 180);
    return () => window.clearTimeout(timer);
  }, [selected, refreshKey]);

  const summary = interaction?.summary;
  const matrix = interaction?.matrix ?? [];
  const conflicts = interaction?.conflicts ?? [];
  const alerts = interaction?.pgx_alerts ?? [];
  const enzymes = presets?.enzymes ?? ["CYP1A2", "CYP2C9", "CYP2C19", "CYP2D6", "CYP3A4", "CYP3A5"];
  const targetRow = matrix[0];
  const activePresetData = presets?.presets.find((item) => item.id === activePreset) ?? null;

  const chartData = useMemo(() => {
    return [...(faers?.top_events ?? [])]
      .filter((event) => event.prr != null)
      .sort((a, b) => (b.prr ?? 0) - (a.prr ?? 0))
      .slice(0, 9)
      .map((event) => ({
        term: event.term.length > 24 ? event.term.slice(0, 23) + "…" : event.term,
        full: event.term,
        prr: Number((event.prr ?? 0).toFixed(2)),
        count: event.count,
        pct: event.pct,
        high: (event.prr ?? 0) >= 2,
        moderate: (event.prr ?? 0) >= 1 && (event.prr ?? 0) < 2,
      }));
  }, [faers]);

  const prrAxis = useMemo(() => {
    const max = Math.max(3, ...chartData.map((item) => item.prr));
    const stops = [3, 10, 30, 100, 300, 1000];
    const top = stops.find((stop) => stop >= max * 1.1) ?? 1000;
    const ticks = [0.25, 0.5, 1, 2, 5, 10, 25, 50, 100, 250].filter((tick) => tick < top);
    return { top, ticks: [...ticks, top] };
  }, [chartData]);

  const addOptions = (presets?.formulary ?? []).filter(
    (item) => !selected.some((name) => name.toLowerCase() === item.name.toLowerCase())
  );

  function applyPreset(preset: SafetyPreset) {
    setSelected(preset.drugs);
    setActivePreset(preset.id);
    setBrief(null);
    setRefreshKey((value) => value + 1);
  }

  function addDrug(name: string) {
    if (!name) return;
    setSelected((current) =>
      current.length >= 6 || current.includes(name) ? current : [...current, name]
    );
    setActivePreset(null);
    setBrief(null);
  }

  function removeDrug(name: string) {
    setSelected((current) => (current.length <= 2 ? current : current.filter((item) => item !== name)));
    setActivePreset(null);
    setBrief(null);
  }

  async function generateBrief() {
    if (selected.length < 2) return;
    setBriefLoading(true);
    setError(null);
    try {
      const data = await api.safetyInteractions({ drugs: selected, include_llm: true });
      setInteraction(data);
      setBrief(data.llm);
      if (data.llm && !data.llm.ok) {
        setError(data.llm.error ?? "The model service did not return a synthesis.");
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "AI synthesis failed.");
    } finally {
      setBriefLoading(false);
    }
  }

  const riskTone: Tone =
    summary?.risk_level === "high" ? "alert" : summary?.risk_level === "moderate" ? "amber" : "safe";

  return (
    <div className="workstation-page space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="eyebrow">Module 04 · Pharmacovigilance</div>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight md:text-3xl">
            Drug Safety Intelligence
          </h1>
          <p className="mt-2 max-w-2xl text-xs leading-6 text-muted">
            FDA FAERS disproportionality, curated CYP450 cross-inhibition, and CPIC
            pharmacogenomic actions for a patient medication list — resolved live and cached for
            24 hours.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {summary && <Badge tone={riskTone}>{summary.risk_level} risk</Badge>}
          <Badge tone="neutral">
            <ShieldAlert className="h-3 w-3" />
            OpenFDA + CPIC
          </Badge>
          <DossierExport
            lab="drug-safety"
            formats={["pdf", "csv"]}
            title="Drug safety dossier"
            disabled={!interaction}
            context={{
              drugs: selected,
              faers,
              interactions: interaction,
              brief,
            }}
          />
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setRefreshKey((value) => value + 1)}
            disabled={faersLoading || interactionLoading}
          >
            <RefreshCw
              className={cn("h-3.5 w-3.5", (faersLoading || interactionLoading) && "animate-spin")}
            />
            Refresh
          </Button>
        </div>
      </header>

      {error && (
        <div className="flex items-start gap-2 rounded-lg border border-alert/30 bg-alert/10 px-4 py-3 text-xs text-alert">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span className="flex-1">{error}</span>
          <button
            type="button"
            onClick={() => setError(null)}
            aria-label="Dismiss error"
            className="text-alert/70 transition-colors hover:text-alert"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      <Card>
        <CardContent className="flex flex-col gap-3 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="eyebrow mr-1">Case presets</span>
            {(presets?.presets ?? []).map((preset) => (
              <button
                key={preset.id}
                type="button"
                onClick={() => applyPreset(preset)}
                className={cn(
                  "rounded-full border px-2.5 py-1 font-mono text-[9px] uppercase tracking-[0.1em] transition-colors",
                  activePreset === preset.id
                    ? "border-accent/40 bg-accent/10 text-accent-strong"
                    : "border-hairline bg-canvas/60 text-muted hover:border-hairline-hover hover:text-ink"
                )}
              >
                {preset.label}
              </button>
            ))}
            {loadingPresets && <Loader2 className="h-3.5 w-3.5 animate-spin text-muted" />}
          </div>

          <div className="flex flex-wrap items-center gap-1.5 border-t border-hairline pt-3">
            <span className="eyebrow mr-1">Regimen</span>
            {selected.map((name, index) => (
              <span
                key={name}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px]",
                  index === 0
                    ? "border-accent/30 bg-accent/10 text-accent-strong"
                    : "border-hairline bg-canvas/60 text-muted"
                )}
              >
                {index === 0 && (
                  <span className="text-[8px] uppercase tracking-[0.14em] text-accent-strong">index</span>
                )}
                {name}
                {selected.length > 2 && (
                  <button
                    type="button"
                    onClick={() => removeDrug(name)}
                    aria-label={"Remove " + name}
                    className="text-muted transition-colors hover:text-alert"
                  >
                    <X className="h-3 w-3" />
                  </button>
                )}
              </span>
            ))}
            <select
              aria-label="Add co-medication"
              value=""
              onChange={(event) => addDrug(event.target.value)}
              disabled={selected.length >= 6 || !presets}
              className="h-7 rounded-full border border-dashed border-hairline bg-transparent px-2.5 font-mono text-[9px] uppercase tracking-[0.1em] text-muted outline-none transition-colors hover:border-accent/40 hover:text-accent-strong disabled:cursor-not-allowed disabled:opacity-40"
            >
              <option value="" className="bg-panel">
                + Add co-medication
              </option>
              {addOptions.map((item) => (
                <option key={item.key} value={item.name} className="bg-panel">
                  {item.name}
                </option>
              ))}
            </select>
          </div>

          {activePresetData && (
            <p className="text-[10px] leading-4 text-muted">{activePresetData.note}</p>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <Kpi
          label="Compound"
          value={target ?? "--"}
          sub={targetRow?.drug_class ?? "index compound"}
          tone="accent"
          icon={Pill}
        />
        <Kpi
          label="FAERS PRR signal"
          value={faers?.top_prr != null ? fixed(faers.top_prr, 2) : "--"}
          unit={faers?.top_prr != null ? "x" : undefined}
          sub={faers?.top_prr_event ? titleCase(faers.top_prr_event) : "top disproportionality"}
          tone={faers?.top_prr != null && faers.top_prr >= 2 ? "alert" : "safe"}
          icon={Activity}
        />
        <Kpi
          label="CYP450 cross-inhibition"
          value={summary ? String(summary.high_conflicts) : "--"}
          unit={summary ? "high" : undefined}
          sub={summary ? summary.conflict_count + " curated pair conflicts" : "awaiting regimen"}
          tone={summary && summary.high_conflicts > 0 ? "alert" : "safe"}
          icon={ShieldAlert}
        />
        <Kpi
          label="CPIC actionable variants"
          value={summary ? String(summary.pgx_count) : "--"}
          unit={summary ? "alerts" : undefined}
          sub={summary?.genes.length ? summary.genes.join(" · ") : "no curated gene alerts"}
          tone={summary && summary.pgx_count > 0 ? "amber" : "safe"}
          icon={Dna}
        />
      </div>

      <div className="grid grid-cols-12 gap-4">
        <Card className="col-span-12 flex flex-col xl:col-span-7">
          <CardHeader className="flex-row items-start justify-between space-y-0">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-accent-strong" />
                FAERS disproportionality
              </CardTitle>
              <p className="mt-1 text-[11px] leading-5 text-muted">
                Top MedDRA reactions for {target ?? "the index drug"} with proportional reporting
                ratios against the full FAERS background.
              </p>
            </div>
            <div className="shrink-0 text-right font-mono text-[9px] leading-4 text-muted">
              <div>{faers ? nf.format(faers.total_reports) : "--"} reports</div>
              <div>
                {faers?.serious?.serious_pct != null
                  ? fixed(faers.serious.serious_pct, 1) + "% serious"
                  : "serious split --"}
              </div>
            </div>
          </CardHeader>
          <CardContent className="flex flex-1 flex-col">
            {faersLoading ? (
              <div className="grid h-[330px] place-items-center">
                <Loader2 className="h-5 w-5 animate-spin text-accent-strong" />
              </div>
            ) : faers && faers.ok ? (
              chartData.length ? (
                <div className="min-h-[330px] w-full flex-1">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={chartData}
                      layout="vertical"
                      margin={{ top: 4, right: 26, bottom: 0, left: 4 }}
                      barCategoryGap={6}
                    >
                      <CartesianGrid horizontal={false} stroke="var(--bf-border)" strokeDasharray="3 6" />
                      <XAxis
                        type="number"
                        scale="log"
                        domain={[0.25, prrAxis.top]}
                        ticks={prrAxis.ticks}
                        allowDataOverflow
                        tick={{ fontSize: 9, fill: "#71717A" }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <YAxis
                        type="category"
                        dataKey="term"
                        width={150}
                        tick={{ fontSize: 9, fill: "#A1A1AA" }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip
                        content={<PrrTooltip />}
                        cursor={{ fill: "rgba(255,255,255,0.03)" }}
                      />
                      <ReferenceLine x={1} stroke="var(--bf-border)" strokeDasharray="4 4" />
                      <ReferenceLine x={2} stroke="var(--bf-alert)" strokeOpacity={0.5} strokeDasharray="4 4" />
                      <Bar dataKey="prr" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                        {chartData.map((entry) => (
                          <Cell
                            key={entry.full}
                            fill={entry.high ? "#F43F5E" : entry.moderate ? "#F59E0B" : "#38BDF8"}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="grid h-[330px] place-items-center rounded-lg border border-dashed border-hairline text-[11px] text-muted">
                  No FAERS reactions resolved for this compound.
                </div>
              )
            ) : (
              <div className="grid h-[330px] place-items-center rounded-lg border border-dashed border-hairline px-6 text-center text-[11px] leading-5 text-muted">
                {faers?.error ?? "OpenFDA data is unavailable right now."}
              </div>
            )}

            {faers?.ok && (
              <>
                <div className="mt-3">
                  <div className="flex items-center justify-between font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                    <span>Serious reports</span>
                    <span>
                      {nf.format(faers.serious.serious)} /{" "}
                      {nf.format(faers.serious.serious + faers.serious.non_serious)}
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-canvas/60">
                    <div
                      className="h-full rounded-full bg-alert/70"
                      style={{ width: (faers.serious.serious_pct ?? 0) + "%" }}
                    />
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 font-mono text-[9px] uppercase tracking-[0.1em] text-muted">
                  <span className="flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-sm bg-alert" /> PRR ≥ 2.0 signal
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-sm bg-amber" /> 1.0 – 2.0
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-sm bg-accent" /> below baseline
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-px w-4 border-t border-dashed border-zinc-600" /> expected 1.0
                  </span>
                </div>
              </>
            )}

            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-hairline pt-3 font-mono text-[9px] text-muted">
              <span className="flex items-center gap-1.5">
                <Info className="h-3 w-3" />
                {faers ? (faers.cached ? "24 h cache hit" : "live fetch") : "not retrieved"} ·{" "}
                {faers?.retrieved_at ?? "--"}
              </span>
              <span>{faers?.source ?? "FDA FAERS via OpenFDA"}</span>
            </div>
          </CardContent>
        </Card>

        <div className="col-span-12 space-y-4 xl:col-span-5">
          <Card>
            <CardHeader className="flex-row items-start justify-between space-y-0">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <ShieldAlert className="h-4 w-4 text-safe" />
                  CYP450 cross-inhibition
                </CardTitle>
                <p className="mt-1 text-[11px] leading-5 text-muted">
                  Curated substrate, inhibitor, and inducer roles across six hepatic enzymes.
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-1.5 font-mono text-[9px] text-muted">
                {interactionLoading && <Loader2 className="h-3 w-3 animate-spin text-accent-strong" />}
                <span>{summary ? summary.high_conflicts + " high" : "--"}</span>
              </div>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto pb-1" tabIndex={0} role="region" aria-label="Scrollable evidence table">
                <table className="w-full table-fixed border-separate border-spacing-1">
                  <colgroup>
                    <col className="w-[30%]" />
                    {enzymes.map((enzyme) => (
                      <col key={enzyme} className="w-[11.6%]" />
                    ))}
                  </colgroup>
                  <thead>
                    <tr>
                      <th className="pb-1 pl-0.5 text-left font-mono text-[8px] uppercase tracking-[0.12em] text-muted">
                        Drug
                      </th>
                      {enzymes.map((enzyme) => (
                        <th
                          key={enzyme}
                          className="pb-1 text-center font-mono text-[8px] uppercase tracking-[0.1em] text-muted"
                        >
                          {enzyme.replace("CYP", "")}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {matrix.map((row) => (
                      <tr key={row.key}>
                        <td className="pr-1">
                          <div className="truncate text-[11px] font-medium text-ink" title={row.drug}>
                            {row.drug}
                          </div>
                          <div
                            className="truncate font-mono text-[8px] uppercase tracking-[0.1em] text-muted"
                            title={row.drug_class}
                          >
                            {row.known ? row.drug_class : "not curated"}
                          </div>
                        </td>
                        {row.cells.map((cell) => (
                          <td key={cell.enzyme}>
                            <MatrixCell cell={cell} />
                          </td>
                        ))}
                      </tr>
                    ))}
                    {!matrix.length && (
                      <tr>
                        <td colSpan={enzymes.length + 1} className="py-6 text-center text-[11px] text-muted">
                          Select at least two drugs to build the matrix.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-hairline pt-2 font-mono text-[8px] uppercase tracking-[0.1em] text-muted">
                <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-sm bg-alert" /> high</span>
                <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-sm bg-amber" /> moderate</span>
                <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-sm bg-accent" /> low</span>
                <span className="ml-auto normal-case tracking-normal">header = CYP enzyme</span>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-row items-start justify-between space-y-0">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <Dna className="h-4 w-4 text-amber" />
                  CPIC actionable variants
                </CardTitle>
                <p className="mt-1 text-[11px] leading-5 text-muted">
                  Gene-drug pairs with CPIC level A/B guidance.
                </p>
              </div>
              <Badge tone={alerts.length ? "amber" : "safe"} className="shrink-0">
                {alerts.length} alerts
              </Badge>
            </CardHeader>
            <CardContent className="space-y-2">
              {alerts.length ? (
                alerts.map((alert) => (
                  <PgxCard key={alert.drug_key + "-" + alert.gene + "-" + alert.genotype} alert={alert} />
                ))
              ) : (
                <div className="rounded-lg border border-dashed border-hairline px-3 py-6 text-center text-[11px] text-muted">
                  No curated CPIC alerts for this regimen.
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      <div className="grid grid-cols-12 gap-4">
        <Card className="col-span-12 xl:col-span-7">
          <CardHeader className="flex-row items-start justify-between space-y-0">
            <div>
              <CardTitle className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-amber" />
                Interaction ledger
              </CardTitle>
              <p className="mt-1 text-[11px] leading-5 text-muted">
                Pairwise CYP450 conflicts ranked by severity, with a management note for each.
              </p>
            </div>
            <Badge tone={conflicts.some((item) => item.severity === "high") ? "alert" : "neutral"} className="shrink-0">
              {conflicts.length} pairs
            </Badge>
          </CardHeader>
          <CardContent className="space-y-2">
            {conflicts.slice(0, 8).map((conflict) => (
              <ConflictRow key={conflict.id} conflict={conflict} />
            ))}
            {conflicts.length > 8 && (
              <div className="px-1 font-mono text-[9px] text-muted">
                +{conflicts.length - 8} more returned in the API payload
              </div>
            )}
            {!conflicts.length && (
              <div className="rounded-lg border border-dashed border-hairline px-3 py-6 text-center text-[11px] text-muted">
                No curated CYP450 conflicts for this regimen.
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="col-span-12 xl:col-span-5">
          <CardHeader className="flex-row items-start justify-between space-y-0">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-accent-strong" />
                AI safety synthesis
              </CardTitle>
              <p className="mt-1 text-[11px] leading-5 text-muted">
                Free-model narrative grounded on the curated matrix and CPIC findings.
              </p>
            </div>
            {brief?.ok ? (
              <Badge tone="safe" className="shrink-0">
                {brief.provider_label ?? "free fleet"}
              </Badge>
            ) : (
              <Badge tone="neutral" className="shrink-0">
                free LLM
              </Badge>
            )}
          </CardHeader>
          <CardContent className="space-y-3">
            {brief?.ok ? (
              <div className="max-h-[300px] overflow-y-auto whitespace-pre-wrap text-[11px] leading-6 text-ink" tabIndex={0} role="region" aria-label="Evidence text">
                {brief.text}
              </div>
            ) : (
              <p className="text-[11px] leading-6 text-muted">
                Ask the model service for a four-to-six sentence safety brief grounded in the
                curated CYP450 and CPIC findings shown above.
              </p>
            )}

            {brief && !brief.ok && (
              <div className="rounded-lg border border-alert/30 bg-alert/10 px-3 py-2 text-[11px] text-alert">
                {brief.error ?? "The free fleet did not return a synthesis."}
              </div>
            )}

            <Button
              onClick={generateBrief}
              disabled={briefLoading || selected.length < 2}
              className="w-full"
            >
              {briefLoading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              {brief?.ok ? "Regenerate safety brief" : "Generate safety brief"}
            </Button>

            {brief?.ok && (
              <div className="flex flex-wrap items-center gap-2 font-mono text-[9px] text-muted">
                <span className="truncate">{brief.model ?? "free model"}</span>
                {brief.latency_ms != null && <span>· {brief.latency_ms} ms</span>}
                <span>· grounded on curated data</span>
              </div>
            )}

            <p className="border-t border-hairline pt-2 font-mono text-[8px] leading-4 text-muted">
              Research demo only. Not medical advice. FAERS signals are disproportionality
              statistics, not proof of causation.
            </p>
          </CardContent>
        </Card>
      </div>

      <p className="flex items-start gap-2 text-[10px] leading-5 text-muted">
        <Info className="mt-0.5 h-3 w-3 shrink-0" />
        {interaction?.disclaimer ??
          "Curated research demo; not a complete DDI database and not medical advice."}
      </p>
    </div>
  );
}
