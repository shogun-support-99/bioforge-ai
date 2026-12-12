import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  Activity,
  BookOpen,
  Brain,
  FlaskConical,
  HeartPulse,
  Loader2,
  Lock,
  RefreshCw,
  Sparkles,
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
import { api, type DiseaseResponse, type Driver, type LLMResult } from "@/lib/api";
import { DossierExport } from "@/components/DossierExport";
import { cn, fixed, pct } from "@/lib/utils";
import { usePublishAgentContext } from "@/lib/agentContext";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Slider } from "@/components/ui/slider";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

type ModelKey = "cardiovascular" | "diabetes";

const FEATURES = [
  { key: "age", label: "Age", unit: "years", min: 30, max: 80, step: 1 },
  { key: "systolic_bp", label: "Systolic BP", unit: "mmHg", min: 90, max: 190, step: 1 },
  { key: "cholesterol", label: "Total cholesterol", unit: "mg/dL", min: 120, max: 320, step: 1 },
  { key: "glucose", label: "Fasting glucose", unit: "mg/dL", min: 70, max: 220, step: 1 },
  { key: "bmi", label: "Body-mass index", unit: "kg/m2", min: 18, max: 42, step: 0.5 },
  { key: "max_hr", label: "Max heart rate", unit: "bpm", min: 60, max: 200, step: 1 },
];

const HIGH = { age: 72, systolic_bp: 168, cholesterol: 285, glucose: 182, bmi: 36.5, max_hr: 92 };
const HEALTHY = { age: 34, systolic_bp: 112, cholesterol: 168, glucose: 86, bmi: 22, max_hr: 178 };
const PRE_DIABETIC = { age: 58, systolic_bp: 142, cholesterol: 224, glucose: 138, bmi: 31.2, max_hr: 118 };

const MODEL_LABELS: Record<ModelKey, string> = {
  cardiovascular: "Cardiovascular risk · 10-year",
  diabetes: "Type 2 diabetes risk",
};

type Intervention = {
  id: string;
  label: string;
  feature: string;
  delta: number;
  note: string;
};

/** Five 1-click clinical interventions applied to the locked baseline snapshot. */
const INTERVENTIONS: Intervention[] = [
  { id: "hba1c", label: "−1.0% HbA1c", feature: "glucose", delta: -28, note: "≈ −28 mg/dL fasting glucose" },
  { id: "sbp", label: "−15 mmHg Systolic BP", feature: "systolic_bp", delta: -15, note: "antihypertensive effect" },
  { id: "ldl", label: "−30 mg/dL LDL", feature: "cholesterol", delta: -30, note: "lipid-lowering effect" },
  { id: "bmi", label: "−3.0 BMI", feature: "bmi", delta: -3, note: "weight reduction" },
  { id: "smoking", label: "Smoking Cessation", feature: "max_hr", delta: 8, note: "≈ +8 bpm conditioning proxy" },
];

function RiskGauge({ value, color }: { value: number; color: string }) {
  const clamped = Math.max(0, Math.min(1, value));
  const angle = Math.PI * (1 - clamped);
  const x = 110 + 70 * Math.cos(angle);
  const y = 110 - 70 * Math.sin(angle);
  const circumference = Math.PI * 90;

  return (
    <div className="relative">
      <svg viewBox="0 0 220 132" className="w-full text-ink">
        <path d="M 20 110 A 90 90 0 0 1 200 110" fill="none" stroke="var(--bf-border)" strokeWidth="14" strokeLinecap="round" />
        <path
          d="M 20 110 A 90 90 0 0 1 200 110"
          fill="none"
          stroke={color}
          strokeWidth="14"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - clamped)}
          style={{ transition: "stroke-dashoffset 700ms cubic-bezier(0.22,1,0.36,1)" }}
        />
        <line
          x1="110"
          y1="110"
          x2={x}
          y2={y}
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          style={{ transition: "all 700ms cubic-bezier(0.22,1,0.36,1)" }}
        />
        <circle cx="110" cy="110" r="5" fill="currentColor" />
      </svg>
      <div className="pointer-events-none absolute inset-x-0 bottom-1 text-center">
        <div className="text-4xl font-semibold tracking-tight mono-num" style={{ color }}>
          {(clamped * 100).toFixed(1)}%
        </div>
      </div>
    </div>
  );
}

export function DiseaseTriagePage() {
  const location = useLocation();
  const [modelKey, setModelKey] = useState<ModelKey>("cardiovascular");
  const [values, setValues] = useState<Record<string, number>>(HIGH);
  const [data, setData] = useState<DiseaseResponse | null>(null);
  const [summary, setSummary] = useState<LLMResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [baseline, setBaseline] = useState<{
    values: Record<string, number>;
    risks: Record<ModelKey, number | null>;
  } | null>(null);
  const [interventions, setInterventions] = useState<string[]>([]);
  const [whatIf, setWhatIf] = useState<Record<ModelKey, number> | null>(null);
  const [whatIfLoading, setWhatIfLoading] = useState(false);
  const whatIfSeq = useRef(0);

  usePublishAgentContext(
    {
      route: location.pathname,
      active_name: modelKey === "cardiovascular" ? "Cardiovascular risk model" : "Type 2 diabetes model",
      active_target: modelKey,
    },
    [location.pathname, modelKey]
  );

  async function predict(includeLlm = false) {
    if (includeLlm) setSummaryLoading(true);
    else setLoading(true);
    setError(null);
    try {
      const response = await api.diseasePredict({
        model_key: modelKey,
        features: values,
        include_pubmed: true,
        include_llm: includeLlm,
      });
      setData(response);
      if (includeLlm && response.llm) setSummary(response.llm);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Prediction failed.");
    } finally {
      setLoading(false);
      setSummaryLoading(false);
    }
  }

  async function lockBaseline() {
    const snapshot = { ...values };
    const risks: Record<ModelKey, number | null> = {
      cardiovascular: modelKey === "cardiovascular" ? prediction?.risk ?? null : null,
      diabetes: modelKey === "diabetes" ? prediction?.risk ?? null : null,
    };
    setBaseline({ values: snapshot, risks });
    setInterventions([]);
    setWhatIf(null);
    try {
      const models: ModelKey[] = ["cardiovascular", "diabetes"];
      const [cvd, diabetes] = await Promise.all(
        models.map((key) =>
          api.diseasePredict({
            model_key: key,
            features: snapshot,
            include_pubmed: false,
            include_llm: false,
          })
        )
      );
      setBaseline((current) =>
        current && current.values === snapshot
          ? {
              ...current,
              risks: { cardiovascular: cvd.prediction.risk, diabetes: diabetes.prediction.risk },
            }
          : current
      );
    } catch {
      // The locally known model risk remains a valid baseline if refetching fails.
    }
  }

  function unlockBaseline() {
    whatIfSeq.current += 1;
    setBaseline(null);
    setInterventions([]);
    setWhatIf(null);
    setWhatIfLoading(false);
  }

  function toggleIntervention(id: string) {
    setInterventions((current) =>
      current.includes(id) ? current.filter((entry) => entry !== id) : [...current, id]
    );
  }

  const interventionValues = useMemo(() => {
    if (!baseline) return null;
    const next = { ...baseline.values };
    for (const id of interventions) {
      const item = INTERVENTIONS.find((entry) => entry.id === id);
      if (!item) continue;
      const feature = FEATURES.find((entry) => entry.key === item.feature);
      if (!feature) continue;
      next[item.feature] = Math.max(
        feature.min,
        Math.min(feature.max, next[item.feature] + item.delta)
      );
    }
    return next;
  }, [baseline, interventions]);

  useEffect(() => {
    if (!baseline || !interventionValues || interventions.length === 0) {
      whatIfSeq.current += 1;
      setWhatIf(null);
      setWhatIfLoading(false);
      return;
    }
    const seq = ++whatIfSeq.current;
    setWhatIfLoading(true);
    const models: ModelKey[] = ["cardiovascular", "diabetes"];
    Promise.all(
      models.map((key) =>
        api.diseasePredict({
          model_key: key,
          features: interventionValues,
          include_pubmed: false,
          include_llm: false,
        })
      )
    )
      .then(([cvd, diabetes]) => {
        if (whatIfSeq.current !== seq) return;
        setWhatIf({ cardiovascular: cvd.prediction.risk, diabetes: diabetes.prediction.risk });
      })
      .catch(() => {
        if (whatIfSeq.current === seq) setWhatIf(null);
      })
      .finally(() => {
        if (whatIfSeq.current === seq) setWhatIfLoading(false);
      });
  }, [baseline, interventionValues, interventions.length]);

  useEffect(() => {
    const timer = window.setTimeout(() => predict(false), 280);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [modelKey, values]);

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const preset = params.get("preset");
    if (preset === "healthy") setValues(HEALTHY);
    if (preset === "high") setValues(HIGH);
    const requestedModel = params.get("model");
    if (requestedModel === "diabetes" || requestedModel === "cardiovascular") {
      setModelKey(requestedModel);
    }
  }, [location.search]);

  const prediction = data?.prediction;
  const drivers = useMemo(() => (prediction?.drivers ?? []).slice(0, 6), [prediction]);
  const tierColor = prediction?.tier?.color ?? "#38BDF8";
  const modelMeta = data?.model_meta ?? {};
  const topDriver = prediction?.top_factors?.[0];

  return (
    <div className="workstation-page space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="eyebrow">Module 02 · Explainability</div>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight md:text-3xl">Explainable Disease Triage</h1>
          <p className="mt-2 max-w-2xl text-xs leading-6 text-muted">
            Calibrated cardiometabolic models with exact SHAP attribution, PubMed grounding, and a
            cited model synthesis.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <DossierExport
            lab="disease-triage"
            formats={["pdf", "csv"]}
            title={(prediction?.model_label ?? modelKey) + " triage dossier"}
            disabled={!prediction}
            context={{
              model_key: modelKey,
              prediction: prediction ?? null,
              evidence: data?.evidence ?? [],
              summary,
            }}
          />
          <div className="flex rounded-lg border border-hairline bg-panel p-1">
            {(["cardiovascular", "diabetes"] as ModelKey[]).map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => setModelKey(key)}
                className={cn(
                  "rounded-md px-3 py-1.5 text-[11px] font-semibold transition-colors",
                  modelKey === key ? "bg-accent/15 text-accent-strong" : "text-muted hover:text-ink"
                )}
              >
                {key === "cardiovascular" ? "CVD" : "Diabetes"}
              </button>
            ))}
          </div>
          <Badge tone="safe">
            <HeartPulse className="h-3 w-3" /> exact SHAP
          </Badge>
        </div>
      </header>

      {error && <div className="rounded-lg border border-alert/30 bg-alert/10 px-4 py-3 text-xs text-alert">{error}</div>}

      <div className="grid grid-cols-12 gap-4">
        <aside className="col-span-12 space-y-4 xl:col-span-3">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center justify-between">
                <span>Biomarker rail</span>
                <Activity className="h-3.5 w-3.5 text-accent-strong" />
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-5">
              <div>
                <div className="eyebrow mb-2">Clinical cohort presets</div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setValues(HEALTHY)}
                    className="rounded-lg border border-safe/30 bg-safe/10 px-3 py-1.5 text-[11px] font-medium text-safe transition-colors hover:bg-safe/15"
                  >
                    Healthy Baseline
                  </button>
                  <button
                    type="button"
                    onClick={() => setValues(PRE_DIABETIC)}
                    className="rounded-lg border border-amber/30 bg-amber/10 px-3 py-1.5 text-[11px] font-medium text-amber transition-colors hover:bg-amber/15"
                  >
                    Pre-Diabetic Metabolic
                  </button>
                  <button
                    type="button"
                    onClick={() => setValues(HIGH)}
                    className="rounded-lg border border-alert/30 bg-alert/10 px-3 py-1.5 text-[11px] font-medium text-alert transition-colors hover:bg-alert/15"
                  >
                    High-Risk CVD + T2D
                  </button>
                </div>
              </div>
              <div className="rounded-lg border border-hairline bg-canvas/50 p-3" data-testid="whatif-controls">
                <div className="flex items-center justify-between gap-2">
                  <div className="eyebrow flex items-center gap-1.5">
                    <FlaskConical className="h-3 w-3 text-accent-strong" /> Clinical What-If
                  </div>
                  {baseline && (
                    <button
                      type="button"
                      data-testid="unlock-baseline"
                      onClick={unlockBaseline}
                      className="font-mono text-[8px] uppercase tracking-[0.12em] text-muted transition-colors hover:text-ink"
                    >
                      Unlock
                    </button>
                  )}
                </div>
                {!baseline ? (
                  <>
                    <p className="mt-2 text-[10px] leading-4 text-muted">
                      Freeze this patient snapshot, then toggle realistic interventions.
                    </p>
                    <Button
                      data-testid="lock-baseline"
                      size="sm"
                      className="mt-2.5 h-auto min-h-8 w-full whitespace-normal px-3 py-2 text-center leading-tight"
                      onClick={() => void lockBaseline()}
                      disabled={!prediction}
                    >
                      <Lock className="h-3.5 w-3.5" /> Lock Baseline &amp; Simulate Interventions
                    </Button>
                  </>
                ) : (
                  <>
                    <p className="mt-1.5 font-mono text-[9px] text-muted">
                      Baseline locked · {interventions.length} active
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {INTERVENTIONS.map((item) => {
                        const active = interventions.includes(item.id);
                        return (
                          <button
                            key={item.id}
                            type="button"
                            data-testid={"intervention-" + item.id}
                            aria-pressed={active}
                            title={item.note}
                            onClick={() => toggleIntervention(item.id)}
                            className={cn(
                              "rounded-lg border px-2.5 py-1 text-[10px] font-medium transition-colors",
                              active
                                ? "border-safe/45 bg-safe/15 text-safe"
                                : "border-hairline bg-panel text-muted hover:text-ink"
                            )}
                          >
                            {item.label}
                          </button>
                        );
                      })}
                    </div>
                    <p className="mt-2 font-mono text-[8px] leading-4 text-muted">
                      Interventions apply to the locked snapshot only.
                    </p>
                  </>
                )}
              </div>
              {FEATURES.map((feature) => (
                <div key={feature.key}>
                  <div className="flex items-baseline justify-between gap-2">
                    <label className="text-[11px] text-muted">{feature.label}</label>
                    <span className="font-mono text-[11px] text-ink">
                      {feature.key === "bmi" ? values[feature.key].toFixed(1) : values[feature.key]}
                      <span className="ml-1 text-[9px] text-muted">{feature.unit}</span>
                    </span>
                  </div>
                  <Slider
                    aria-label={feature.label}
                    className="mt-2.5"
                    min={feature.min}
                    max={feature.max}
                    step={feature.step}
                    value={[values[feature.key]]}
                    disabled={baseline !== null}
                    onValueChange={(next) => setValues((current) => ({ ...current, [feature.key]: next[0] }))}
                  />
                </div>
              ))}
              <p className="border-t border-hairline pt-3 font-mono text-[9px] leading-4 text-muted">
                Synthetic cohort · not real patient data · research demo only.
              </p>
            </CardContent>
          </Card>
        </aside>

        <div className="col-span-12 space-y-4 xl:col-span-9">
          <div className="grid gap-4 lg:grid-cols-[1.15fr_1fr]">
            <Card>
              <CardHeader className="flex-row items-center justify-between">
                <CardTitle>{prediction?.model_label ?? "Cardiovascular Risk"}</CardTitle>
                <Badge tone={prediction && prediction.risk_pct >= 30 ? "alert" : prediction && prediction.risk_pct >= 15 ? "amber" : "safe"}>
                  {prediction?.tier?.label ?? "calculating"}
                </Badge>
              </CardHeader>
              <CardContent>
                <RiskGauge value={prediction?.risk ?? 0} color={tierColor} />
                <div className="mt-2 grid grid-cols-3 gap-3 border-t border-hairline pt-4">
                  <div>
                    <div className="eyebrow">Test AUC</div>
                    <div className="mt-1 text-lg font-semibold mono-num">{fixed(Number(modelMeta.auc), 3)}</div>
                  </div>
                  <div>
                    <div className="eyebrow">Prevalence</div>
                    <div className="mt-1 text-lg font-semibold mono-num">{pct(Number(modelMeta.prevalence), 1)}</div>
                  </div>
                  <div>
                    <div className="eyebrow">Cohort</div>
                    <div className="mt-1 text-lg font-semibold mono-num">{String(modelMeta.n_total ?? "--")}</div>
                  </div>
                </div>
                {topDriver && (
                  <div className="mt-3 rounded-lg border border-hairline bg-canvas/60 px-3 py-2 text-[10px] text-muted">
                    Top driver: <span className="text-ink">{topDriver.label}</span>{" "}
                    <span className="font-mono text-alert">{topDriver.shap >= 0 ? "+" : ""}{topDriver.shap.toFixed(3)}</span>
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex-row items-center justify-between">
                <CardTitle>SHAP contribution</CardTitle>
                {loading && <Loader2 className="h-3.5 w-3.5 animate-spin text-accent-strong" />}
              </CardHeader>
              <CardContent>
                <div className="h-[300px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={drivers} layout="vertical" margin={{ top: 4, right: 14, bottom: 4, left: 4 }}>
                      <CartesianGrid stroke="var(--bf-border)" strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" tick={{ fill: "#71717A", fontSize: 9 }} stroke="var(--bf-border)" />
                      <YAxis
                        type="category"
                        dataKey="label"
                        width={108}
                        tick={{ fill: "#A1A1AA", fontSize: 9 }}
                        stroke="var(--bf-border)"
                      />
                      <Tooltip
                        content={({ active, payload }) => {
                          if (!active || !payload?.length) return null;
                          const driver = payload[0].payload as Driver;
                          return (
                            <div className="rounded-lg border border-hairline bg-panel px-3 py-2 text-[10px] shadow-xl">
                              <div className="font-medium text-ink">{driver.label}</div>
                              <div className="mt-1 font-mono text-muted">SHAP {driver.shap.toFixed(4)}</div>
                              <div className="font-mono text-muted">{driver.direction} risk</div>
                            </div>
                          );
                        }}
                      />
                      <ReferenceLine x={0} stroke="#3F3F46" />
                      <Bar dataKey="shap" barSize={10} radius={[2, 2, 2, 2]}>
                        {drivers.map((driver) => (
                          <Cell key={driver.feature} fill={driver.shap >= 0 ? "#E11D48" : "#10B981"} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>
          </div>

          {baseline && (
            <Card data-testid="whatif-panel">
              <CardHeader className="flex-row items-center justify-between">
                <CardTitle>Baseline vs Post-Intervention</CardTitle>
                <Badge tone={interventions.length ? "accent" : "neutral"}>
                  {whatIfLoading ? "recalculating" : interventions.length + " active"}
                </Badge>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="rounded-lg border border-hairline bg-canvas/50 px-3 py-2 font-mono text-[9px] leading-4 text-muted">
                  Locked snapshot · toggling chips recalculates both models live. Δ is exact
                  post − baseline in percentage points. Tree ensembles can be locally
                  non-monotonic at out-of-distribution corners.
                </p>
                {(["cardiovascular", "diabetes"] as ModelKey[]).map((key) => {
                  const base = baseline.risks[key];
                  const post = interventions.length ? whatIf?.[key] ?? null : base;
                  const delta = base != null && post != null ? (post - base) * 100 : null;
                  const improved = delta != null && delta < 0;
                  return (
                    <div key={key} data-testid={"whatif-" + key}>
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <span className="text-[11px] font-medium text-ink">{MODEL_LABELS[key]}</span>
                        <span
                          data-testid={"whatif-" + key + "-delta"}
                          className={cn(
                            "font-mono text-[11px]",
                            improved ? "text-safe" : delta != null && delta > 0 ? "text-alert" : "text-muted"
                          )}
                        >
                          {base == null || post == null
                            ? "--"
                            : pct(base) +
                              " → " +
                              pct(post) +
                              " (Δ " +
                              (delta! >= 0 ? "+" : "") +
                              delta!.toFixed(1) +
                              "%)"}
                        </span>
                      </div>
                      <div className="mt-1.5 space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="w-14 shrink-0 font-mono text-[8px] uppercase tracking-[0.1em] text-muted">
                            Baseline
                          </span>
                          <div className="h-2 flex-1 overflow-hidden rounded-full bg-elevated">
                            <div
                              className="h-full rounded-full bg-muted/50"
                              style={{ width: Math.max(0, Math.min(100, (base ?? 0) * 100)) + "%" }}
                            />
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="w-14 shrink-0 font-mono text-[8px] uppercase tracking-[0.1em] text-muted">
                            Post
                          </span>
                          <div className="h-2 flex-1 overflow-hidden rounded-full bg-elevated">
                            <div
                              className={cn(
                                "h-full rounded-full transition-all duration-500",
                                improved ? "bg-safe" : "bg-alert"
                              )}
                              style={{ width: Math.max(0, Math.min(100, (post ?? 0) * 100)) + "%" }}
                            />
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
                {interventions.length > 0 && (
                  <p className="border-t border-hairline pt-2 font-mono text-[8px] leading-4 text-muted">
                    Active: {interventions.map((id) => INTERVENTIONS.find((item) => item.id === id)?.label).join(" · ")}
                  </p>
                )}
              </CardContent>
            </Card>
          )}

          <Card>
            <CardContent className="pt-5">
              <Tabs defaultValue="evidence">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <TabsList>
                    <TabsTrigger value="evidence">
                      <BookOpen className="h-3 w-3" /> PubMed
                    </TabsTrigger>
                    <TabsTrigger value="summary">
                      <Brain className="h-3 w-3" /> AI synthesis
                    </TabsTrigger>
                    <TabsTrigger value="drivers">Drivers</TabsTrigger>
                  </TabsList>
                  <Button size="sm" variant="secondary" onClick={() => predict(false)} disabled={loading}>
                    <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} /> Refresh
                  </Button>
                </div>

                <TabsContent value="evidence">
                  <div className="grid gap-3 md:grid-cols-2">
                    {(data?.evidence ?? []).map((item) => (
                      <div key={item.driver.feature} className="rounded-lg border border-hairline bg-canvas/60 p-4">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
                            {item.driver.label}
                          </span>
                          <span className={cn("font-mono text-[10px]", item.driver.shap >= 0 ? "text-alert" : "text-safe")}>
                            {item.driver.shap >= 0 ? "+" : ""}
                            {item.driver.shap.toFixed(3)}
                          </span>
                        </div>
                        {(item.papers.papers as any[] | undefined)?.length ? (
                          (item.papers.papers as any[]).slice(0, 2).map((paper) => (
                            <div key={paper.pmid} className="mt-3 border-t border-hairline/70 pt-3">
                              <a
                                href={paper.url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-[11px] font-medium leading-5 text-ink transition-colors hover:text-accent-strong"
                              >
                                {paper.title}
                              </a>
                              <div className="mt-1 font-mono text-[9px] text-muted">
                                PMID {paper.pmid} · {paper.journal} · {paper.year}
                              </div>
                              <p className="mt-1.5 line-clamp-3 text-[10px] leading-5 text-muted">{paper.abstract}</p>
                            </div>
                          ))
                        ) : (
                          <p className="mt-3 text-[10px] text-muted">No PubMed records returned for this factor.</p>
                        )}
                      </div>
                    ))}
                  </div>
                </TabsContent>

                <TabsContent value="summary">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="max-w-xl text-[11px] leading-5 text-muted">
                      Grounded in the two PubMed abstracts above. Every claim must carry a PMID from the supplied evidence.
                    </p>
                    <Button size="sm" onClick={() => predict(true)} disabled={summaryLoading || !data}>
                      {summaryLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
                      {summaryLoading ? "Synthesizing..." : "Generate cited synthesis"}
                    </Button>
                  </div>
                  {summary && (
                    <div className="mt-4 rounded-lg border border-hairline bg-canvas/60 p-4">
                      <div className="flex items-center gap-2">
                        <Badge tone={summary.ok ? "accent" : "alert"}>
                          {summary.ok ? summary.provider_label ?? "free model" : "fleet unavailable"}
                        </Badge>
                        {summary.latency_ms != null && (
                          <span className="font-mono text-[9px] text-muted">{summary.latency_ms} ms</span>
                        )}
                      </div>
                      <p className="mt-3 whitespace-pre-line text-xs leading-6 text-ink">
                        {summary.ok ? summary.text : summary.error}
                      </p>
                    </div>
                  )}
                </TabsContent>

                <TabsContent value="drivers">
                  <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Scrollable feature table">
                    <table className="w-full min-w-[560px] text-left text-xs">
                      <thead>
                        <tr className="border-b border-hairline font-mono text-[9px] uppercase tracking-[0.14em] text-muted">
                          <th className="py-2 pr-3">Factor</th>
                          <th className="py-2 pr-3">Value</th>
                          <th className="py-2 pr-3">SHAP</th>
                          <th className="py-2 pr-3">Effect</th>
                          <th className="py-2 pr-3">Typical</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(prediction?.drivers ?? []).map((driver) => (
                          <tr key={driver.feature} className="border-b border-hairline/60">
                            <td className="py-2.5 pr-3 text-ink">{driver.label}</td>
                            <td className="py-2.5 pr-3 font-mono text-[10px] text-muted">
                              {driver.value.toFixed(1)} {driver.unit}
                            </td>
                            <td className={cn("py-2.5 pr-3 font-mono text-[10px]", driver.shap >= 0 ? "text-alert" : "text-safe")}>
                              {driver.shap >= 0 ? "+" : ""}
                              {driver.shap.toFixed(4)}
                            </td>
                            <td className="py-2.5 pr-3 text-[10px] text-muted">{driver.direction}</td>
                            <td className="py-2.5 pr-3 font-mono text-[10px] text-muted">{driver.normal}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </TabsContent>
              </Tabs>
            </CardContent>
          </Card>
        </div>
      </div>

      <div className="flex items-center justify-between border-t border-hairline pt-4 font-mono text-[9px] text-muted">
        <span>Research demo · not a clinical device and not medical advice.</span>
        <Link className="transition-colors hover:text-muted" to="/studio/mutation-docking">
          Next: Mutation Docking →
        </Link>
      </div>
    </div>
  );
}
