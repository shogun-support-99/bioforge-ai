import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  ArrowUpDown,
  Atom,
  Bolt,
  Crosshair,
  FlaskConical,
  Loader2,
  Play,
  Sparkles,
  Zap,
} from "lucide-react";
import {
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, type Candidate, type DockResult, type HitInspectResponse, type HitInspectRGroup, type HitToLeadPreset, type LLMResult } from "@/lib/api";
import { cn, fixed, pct } from "@/lib/utils";
import { DossierExport } from "@/components/DossierExport";
import { Mol2DCard } from "@/components/Mol2DCard";
import { MolViewer3D } from "@/components/MolViewer3D";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Slider } from "@/components/ui/slider";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const DEFAULT_SMILES = "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1";
const SORTABLE: { key: keyof Candidate; label: string }[] = [
  { key: "name", label: "Candidate" },
  { key: "transform", label: "Edit" },
  { key: "qed", label: "QED" },
  { key: "tox21", label: "Tox21" },
  { key: "herg", label: "hERG" },
  { key: "score", label: "Score" },
];

function num(value: unknown, fallback = 0): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

export function HitToLeadPage() {
  const location = useLocation();
  const [preset, setPreset] = useState<HitToLeadPreset | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [target, setTarget] = useState("EGFR");
  const [seed, setSeed] = useState(DEFAULT_SMILES);
  const [count, setCount] = useState(15);
  const [selected, setSelected] = useState<string | null>(null);
  const [dock, setDock] = useState<DockResult | null>(null);
  const [dockName, setDockName] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [docking, setDocking] = useState(false);
  const [critique, setCritique] = useState<LLMResult | null>(null);
  const [critiquing, setCritiquing] = useState(false);
  const [sortKey, setSortKey] = useState<keyof Candidate>("score");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [inspection, setInspection] = useState<HitInspectResponse | null>(null);
  const [inspectLoading, setInspectLoading] = useState(false);
  const [inspectError, setInspectError] = useState<string | null>(null);
  const [activeTransform, setActiveTransform] = useState<string | null>(null);
  const inspectSeq = useRef(0);

  async function loadPreset() {
    setLoading(true);
    setError(null);
    try {
      const data = await api.hitToLeadPreset();
      const bundle = data.bundle;
      setPreset(data);
      setTarget(bundle.target || "EGFR");
      setSeed(bundle.seed_smiles || DEFAULT_SMILES);
      setCount(Math.max(5, Math.min(15, bundle.candidates.length)));
      setSelected(bundle.top_candidate?.name ?? bundle.candidates[0]?.name ?? null);
      setDock(bundle.top_dock ?? null);
      setDockName(bundle.top_candidate?.name ?? null);
      setCritique(null);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Unable to load the showcase preset.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadPreset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.search]);

  const rows = preset?.bundle.candidates ?? [];
  const selectedRow = rows.find((row) => row.name === selected) ?? rows[0];

  async function runInspection(smiles: string, name?: string, transformKey: string | null = null) {
    if (!smiles) return;
    const seq = ++inspectSeq.current;
    setInspectLoading(true);
    setInspectError(null);
    try {
      const theme = document.documentElement.dataset.theme === "abyssal" ? "dark" : "light";
      const data = await api.hitToLeadInspect({ smiles, name, theme });
      if (seq !== inspectSeq.current) return;
      setInspection(data);
      setActiveTransform(transformKey);
    } catch (exc) {
      if (seq !== inspectSeq.current) return;
      setInspectError(exc instanceof Error ? exc.message : "2D inspection failed.");
    } finally {
      if (seq === inspectSeq.current) setInspectLoading(false);
    }
  }

  useEffect(() => {
    if (selectedRow?.smiles) {
      void runInspection(selectedRow.smiles, selectedRow.name, null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedRow?.smiles]);

  useEffect(() => {
    const observer = new MutationObserver(() => {
      if (selectedRow?.smiles) {
        void runInspection(selectedRow.smiles, selectedRow.name, activeTransform);
      }
    });
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedRow?.smiles, selectedRow?.name, activeTransform]);

  function applyRGroup(group: HitInspectRGroup) {
    if (!group.smiles) return;
    void runInspection(group.smiles, selectedRow?.name, group.key);
  }

  function resetInspection() {
    if (selectedRow?.smiles) {
      void runInspection(selectedRow.smiles, selectedRow.name, null);
    }
  }

  const sorted = useMemo(() => {
    const copy = [...rows];
    copy.sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      if (typeof av === "number" && typeof bv === "number") {
        return sortDir === "asc" ? av - bv : bv - av;
      }
      return sortDir === "asc"
        ? String(av).localeCompare(String(bv))
        : String(bv).localeCompare(String(av));
    });
    return copy;
  }, [rows, sortKey, sortDir]);

  const seedMetrics = preset?.seed ?? {};

  async function runPipeline() {
    setRunning(true);
    setError(null);
    try {
      const data = await api.hitToLeadRun({ target, seed_smiles: seed, analog_count: count, dock: true });
      setPreset({
        bundle: {
          target: data.target,
          seed_smiles: data.seed_smiles,
          chembl: data.chembl,
          candidates: data.candidates,
          top_candidate: data.top_candidate,
          top_dock: data.top_dock,
        },
        seed: data.seed,
        protein_pdb: data.protein_pdb,
        protein_preset: data.protein_preset,
        pocket_center: data.pocket_center,
        box_size: data.box_size,
      });
      setSelected(data.top_candidate?.name ?? null);
      setDock(data.top_dock ?? null);
      setDockName(data.top_candidate?.name ?? null);
      setCritique(null);
      if (data.top_candidate?.smiles) {
        void runInspection(data.top_candidate.smiles, data.top_candidate.name, null);
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Pipeline failed.");
    } finally {
      setRunning(false);
    }
  }

  async function dockSelected() {
    if (!selectedRow) return;
    setDocking(true);
    setError(null);
    try {
      const data = await api.hitToLeadDock({ smiles: selectedRow.smiles, name: selectedRow.name });
      setDock(data.dock);
      setDockName(selectedRow.name);
      setCritique(null);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Docking failed.");
    } finally {
      setDocking(false);
    }
  }

  async function askCritic() {
    if (!preset) return;
    setCritiquing(true);
    try {
      const data = await api.hitToLeadCritique({
        target,
        seed_smiles: seed,
        chembl: preset.bundle.chembl,
        candidates: preset.bundle.candidates,
        dock,
        dock_name: dockName,
      });
      setCritique(data);
    } catch (exc) {
      setCritique({
        ok: false,
        text: "",
        error: exc instanceof Error ? exc.message : "Critique failed.",
      });
    } finally {
      setCritiquing(false);
    }
  }

  function toggleSort(key: keyof Candidate) {
    if (sortKey === key) {
      setSortDir((direction) => (direction === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir(key === "name" || key === "transform" ? "asc" : "desc");
    }
  }

  if (loading && !preset) {
    return (
      <div className="grid min-h-[60vh] place-items-center">
        <div className="flex items-center gap-3 font-mono text-[10px] uppercase tracking-[0.2em] text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin text-accent" /> Loading EGFR showcase
        </div>
      </div>
    );
  }

  const chartPoints = rows.map((row) => ({
    ...row,
    fill: row.herg > 0.6 ? "#F43F5E" : row.herg > 0.3 ? "#F59E0B" : "#10B981",
  }));

  const ranking = [...rows].sort((a, b) => b.score - a.score).slice(0, 6);
  const workbenchPoints = rows.map((row) => ({
    ...row,
    current: false,
    fill: row.herg > 0.6 ? "#F43F5E" : row.herg > 0.3 ? "#F59E0B" : "#10B981",
  }));
  if (inspection) {
    workbenchPoints.push({
      ...(selectedRow ?? rows[0]),
      name: "Live edit",
      smiles: inspection.smiles,
      qed: inspection.properties.qed,
      tox21: inspection.admet.tox21 ?? 0,
      herg: inspection.admet.herg ?? 0,
      current: true,
      fill: "#38BDF8",
    });
  }

  function candidateStatus(row: Candidate): "LEAD" | "VIABLE" | "MODERATE" | "LIABILITY" {
    const sa = typeof row.sa_score === "number" ? row.sa_score : null;
    if ((row.pains_count ?? 0) > 0 || (sa != null && sa > 6) || row.tox21 > 0.7) {
      return "LIABILITY";
    }
    if (row.qed >= 0.6 && row.tox21 < 0.3 && (sa == null || sa <= 4)) return "LEAD";
    if (row.qed >= 0.45 && row.tox21 < 0.5 && (sa == null || sa <= 4.5)) return "VIABLE";
    return "MODERATE";
  }

  function statusTone(status: string) {
    if (status === "LEAD" || status === "VIABLE") return "safe" as const;
    if (status === "MODERATE") return "amber" as const;
    return "alert" as const;
  }

  const chemblOk = Boolean(preset?.bundle.chembl?.ok);
  const chemblLine = chemblOk
    ? "ChEMBL " +
      String(preset?.bundle.chembl.target_chembl_id ?? "") +
      " · " +
      String(preset?.bundle.chembl.pref_name ?? "EGFR") +
      " · median " +
      String(preset?.bundle.chembl.median_ic50_nm ?? "--") +
      " nM"
    : "ChEMBL context unavailable";

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="eyebrow">Module 01 · Screening</div>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight md:text-3xl">Hit-to-Lead Lab</h1>
          <p className="mt-2 max-w-2xl text-xs leading-6 text-muted">
            Enumerate EGFR analogs, rank by QED and predicted Tox21/hERG liability, then dock the
            winner into the 2ITY ATP pocket.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="accent">
            <FlaskConical className="h-3 w-3" /> EGFR / Gefitinib
          </Badge>
          <Button variant="secondary" size="sm" onClick={loadPreset}>
            <Bolt className="h-3.5 w-3.5" /> Preset
          </Button>
          <DossierExport
            lab="hit-to-lead"
            formats={["pdf", "sdf", "csv"]}
            title={target + " hit-to-lead dossier"}
            disabled={!preset || rows.length === 0}
            context={{
              target,
              seed_smiles: seed,
              candidates: rows,
              selected: selectedRow ?? null,
              inspection: inspection
                ? {
                    smiles: inspection.smiles,
                    sa_score: inspection.sa_score,
                    properties: inspection.properties,
                    pains: inspection.pains,
                    brenk: inspection.brenk,
                    admet: inspection.admet,
                  }
                : null,
              dock,
              critique,
              chembl: preset?.bundle.chembl ?? {},
            }}
          />
          <Button size="sm" onClick={runPipeline} disabled={running}>
            {running ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {running ? "Running..." : "Run pipeline"}
          </Button>
        </div>
      </header>

      {error && (
        <div className="rounded-lg border border-alert/30 bg-alert/10 px-4 py-3 text-xs text-alert">{error}</div>
      )}

      <div className="grid grid-cols-12 gap-4">
        <div className="col-span-12 xl:col-span-8">
          <Mol2DCard
            data={inspection}
            loading={inspectLoading}
            error={inspectError}
            activeTransform={activeTransform}
            onTransform={applyRGroup}
            onReset={resetInspection}
            onCopy={() => {
              if (inspection?.smiles) void navigator.clipboard?.writeText(inspection.smiles);
            }}
          />
        </div>

        <div className="col-span-12 space-y-4 xl:col-span-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2">
                  <Zap className="h-3.5 w-3.5 text-accent" /> Optimization space · QED vs Tox21
                </span>
                <Badge tone="neutral">{rows.length} r-derivatives</Badge>
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="h-[250px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 10, right: 14, bottom: 4, left: -14 }}>
                    <CartesianGrid stroke="#27272A" strokeDasharray="3 3" />
                    <XAxis
                      type="number"
                      dataKey="tox21"
                      name="Tox21"
                      domain={[0, 1]}
                      tick={{ fill: "#71717A", fontSize: 9 }}
                      stroke="#27272A"
                    />
                    <YAxis
                      type="number"
                      dataKey="qed"
                      name="QED"
                      domain={[0, 1]}
                      tick={{ fill: "#71717A", fontSize: 9 }}
                      stroke="#27272A"
                    />
                    <Tooltip
                      content={({ active, payload }) => {
                        if (!active || !payload?.length) return null;
                        const point = payload[0].payload as Candidate & { current?: boolean };
                        return (
                          <div className="rounded-lg border border-hairline bg-panel px-3 py-2 text-[10px] shadow-xl">
                            <div className="font-medium text-ink">{point.current ? "Live edit" : point.name}</div>
                            <div className="mt-1 font-mono text-zinc-500">QED {fixed(point.qed, 3)}</div>
                            <div className="font-mono text-zinc-500">Tox21 {fixed(point.tox21, 3)}</div>
                            <div className="font-mono text-zinc-500">SA {point.sa_score == null ? "--" : fixed(point.sa_score, 1)}</div>
                          </div>
                        );
                      }}
                    />
                    <ReferenceLine x={0.3} stroke="#3F3F46" strokeDasharray="4 4" />
                    <ReferenceLine y={0.5} stroke="#3F3F46" strokeDasharray="4 4" />
                    <Scatter data={workbenchPoints} name="Derivatives">
                      {workbenchPoints.map((point, index) => (
                        <Cell
                          key={String(point.name) + index}
                          fill={point.fill}
                          stroke={point.current ? "#38BDF8" : "transparent"}
                          strokeWidth={point.current ? 2 : 0}
                        />
                      ))}
                    </Scatter>
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-1 flex items-center justify-between font-mono text-[9px] text-zinc-600">
                <span className="flex items-center gap-1.5">
                  <span className="h-1.5 w-1.5 rounded-full bg-accent" /> live edit
                </span>
                <span>QED ↑ · Tox21 ↓</span>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2">
                  <Atom className="h-3.5 w-3.5 text-accent" /> Live derivative ranking
                </span>
                <span className="font-mono text-[9px] font-normal text-zinc-600">R₁ substitutions</span>
              </CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left">
                  <thead>
                    <tr className="border-y border-hairline bg-black/20">
                      {["#", "Derivative", "Edit", "QED", "SA", "Status"].map((label) => (
                        <th key={label} className="px-2 py-1.5 font-mono text-[8px] uppercase tracking-[0.14em] text-zinc-600">
                          {label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {ranking.map((row, index) => {
                      const status = candidateStatus(row);
                      return (
                        <tr
                          key={row.name}
                          onClick={() => setSelected(row.name)}
                          className={cn(
                            "cursor-pointer border-b border-hairline/60 text-[10px] transition-colors hover:bg-white/[0.03]",
                            selected === row.name && "bg-accent/[0.06]"
                          )}
                        >
                          <td className="px-2 py-1.5 font-mono text-[9px] text-zinc-600">{String(index + 1).padStart(2, "0")}</td>
                          <td className="px-2 py-1.5 font-medium text-ink">{row.name}</td>
                          <td className="px-2 py-1.5 font-mono text-[9px] text-zinc-500">{row.transform}</td>
                          <td className="px-2 py-1.5 font-mono text-accent">{fixed(row.qed, 2)}</td>
                          <td className="px-2 py-1.5 font-mono text-zinc-400">{row.sa_score == null ? "--" : fixed(row.sa_score, 1)}</td>
                          <td className="px-2 py-1.5">
                            <Badge tone={statusTone(status)} className="px-1.5 py-0 text-[8px] tracking-[0.1em]">
                              {status}
                            </Badge>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <div className="px-2 py-2 font-mono text-[8px] text-zinc-600">
                {rows.length} candidates · server-scored · click to inspect in 2D
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      <div className="grid grid-cols-12 gap-4">
        <aside className="col-span-12 space-y-4 xl:col-span-3">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center justify-between">
                <span>Pipeline inputs</span>
                <Crosshair className="h-3.5 w-3.5 text-accent" />
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <label className="eyebrow">Target</label>
                <Input className="mt-2" value={target} onChange={(event) => setTarget(event.target.value)} />
              </div>
              <div>
                <label className="eyebrow">Seed ligand SMILES</label>
                <textarea
                  value={seed}
                  onChange={(event) => setSeed(event.target.value)}
                  rows={4}
                  className="mt-2 w-full resize-none rounded-lg border border-hairline bg-black/20 p-3 font-mono text-[10px] leading-5 text-ink outline-none focus:border-accent/50"
                />
              </div>
              <div>
                <div className="flex items-center justify-between">
                  <label className="eyebrow">Analog count</label>
                  <span className="font-mono text-xs text-accent">{count}</span>
                </div>
                <Slider
                  className="mt-3"
                  min={5}
                  max={15}
                  step={1}
                  value={[count]}
                  onValueChange={(value) => setCount(value[0])}
                />
              </div>
              <Button className="w-full" onClick={runPipeline} disabled={running}>
                {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                {running ? "Generating + docking..." : "Run live pipeline"}
              </Button>
              <p className="font-mono text-[9px] leading-4 text-zinc-600">
                ChEMBL context → RDKit enumeration → Tox21/hERG → Vina. All remote.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Seed snapshot</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3">
              <div>
                <div className="eyebrow">QED</div>
                <div className="mt-1 text-lg font-semibold mono-num">{fixed(num(seedMetrics.qed), 3)}</div>
              </div>
              <div>
                <div className="eyebrow">MW</div>
                <div className="mt-1 text-lg font-semibold mono-num">{fixed(num(seedMetrics.mw), 1)}</div>
              </div>
              <div>
                <div className="eyebrow">Tox21</div>
                <div className="mt-1 text-lg font-semibold mono-num text-safe">{pct(num(seedMetrics.tox21), 0)}</div>
              </div>
              <div>
                <div className="eyebrow">hERG</div>
                <div className="mt-1 text-lg font-semibold mono-num text-alert">{pct(num(seedMetrics.herg), 0)}</div>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Context</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-[11px] leading-5 text-muted">{chemblLine}</p>
              <div className="mt-3 flex items-center gap-2 font-mono text-[9px] text-zinc-600">
                <span className="h-1.5 w-1.5 rounded-full bg-safe" /> showcase bundle cached
              </div>
            </CardContent>
          </Card>
        </aside>

        <div className="col-span-12 space-y-4 xl:col-span-9">
          <MolViewer3D
            pdb={preset?.protein_pdb ?? ""}
            sdf={dock?.ok ? String(dock.poses_sdf ?? dock.top_pose_sdf ?? "") : null}
            height={430}
            highlightResi={790}
            highlightLabel="T790 gatekeeper"
            title={(dockName ?? "2ITY") + " · docked pose"}
            meta={
              dock?.ok
                ? "2ITY ATP pocket · " + String(dock.engine ?? "vina").toUpperCase() + " " + fixed(num(dock.scores?.[0]), 2) + " kcal/mol"
                : "2ITY · apo ATP pocket"
            }
          />

          <Card>
            <CardContent className="pt-5">
              <Tabs defaultValue="candidates">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <TabsList>
                    <TabsTrigger value="candidates">Candidates</TabsTrigger>
                    <TabsTrigger value="scatter">QED vs Tox21</TabsTrigger>
                    <TabsTrigger value="critique">Chemist critique</TabsTrigger>
                  </TabsList>
                  <div className="flex items-center gap-2">
                    {selectedRow && (
                      <Button variant="secondary" size="sm" onClick={dockSelected} disabled={docking}>
                        {docking ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Crosshair className="h-3.5 w-3.5" />}
                        {docking ? "Docking..." : "Dock " + selectedRow.name}
                      </Button>
                    )}
                  </div>
                </div>

                <TabsContent value="candidates">
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[620px] border-collapse text-left">
                      <thead>
                        <tr className="border-b border-hairline">
                          {SORTABLE.map((column) => (
                            <th key={String(column.key)} className="py-2 pr-3">
                              <button
                                type="button"
                                onClick={() => toggleSort(column.key)}
                                className="flex items-center gap-1 font-mono text-[9px] uppercase tracking-[0.16em] text-zinc-500 transition-colors hover:text-ink"
                              >
                                {column.label}
                                <ArrowUpDown className="h-3 w-3 opacity-50" />
                              </button>
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {sorted.map((row) => (
                          <tr
                            key={row.name}
                            onClick={() => setSelected(row.name)}
                            className={cn(
                              "cursor-pointer border-b border-hairline/60 text-xs transition-colors hover:bg-white/[0.03]",
                              selected === row.name && "bg-accent/[0.06]"
                            )}
                          >
                            <td className="py-2.5 pr-3 font-medium text-ink">
                              {row.name}
                              {dockName === row.name && <span className="ml-2 h-1.5 w-1.5 rounded-full bg-accent inline-block" />}
                            </td>
                            <td className="py-2.5 pr-3 text-[10px] text-muted">{row.transform}</td>
                            <td className="py-2.5 pr-3 font-mono text-[11px] text-ink">{fixed(row.qed, 3)}</td>
                            <td className={cn("py-2.5 pr-3 font-mono text-[11px]", row.tox21 > 0.5 ? "text-alert" : "text-safe")}>
                              {pct(row.tox21, 0)}
                            </td>
                            <td className={cn("py-2.5 pr-3 font-mono text-[11px]", row.herg > 0.5 ? "text-alert" : "text-muted")}>
                              {pct(row.herg, 0)}
                            </td>
                            <td className="py-2.5 pr-3 font-mono text-[11px] font-medium text-accent">{fixed(row.score, 3)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <p className="mt-3 font-mono text-[9px] text-zinc-600">
                    Click a row to select it, then dock the selected analog. Scaffold: BF-01 → BF-15.
                  </p>
                </TabsContent>

                <TabsContent value="scatter">
                  <div className="h-[300px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <ScatterChart margin={{ top: 12, right: 18, bottom: 6, left: -16 }}>
                        <CartesianGrid stroke="#27272A" strokeDasharray="3 3" />
                        <XAxis
                          type="number"
                          dataKey="qed"
                          name="QED"
                          domain={[0, 1]}
                          tick={{ fill: "#71717A", fontSize: 10 }}
                          stroke="#27272A"
                        />
                        <YAxis
                          type="number"
                          dataKey="tox21"
                          name="Tox21"
                          domain={[0, 1]}
                          tick={{ fill: "#71717A", fontSize: 10 }}
                          stroke="#27272A"
                        />
                        <Tooltip
                          content={({ active, payload }) => {
                            if (!active || !payload?.length) return null;
                            const point = payload[0].payload as Candidate;
                            return (
                              <div className="rounded-lg border border-hairline bg-panel px-3 py-2 text-[10px] shadow-xl">
                                <div className="font-medium text-ink">{point.name}</div>
                                <div className="mt-1 font-mono text-zinc-500">QED {fixed(point.qed, 3)}</div>
                                <div className="font-mono text-zinc-500">Tox21 {fixed(point.tox21, 3)}</div>
                                <div className="font-mono text-zinc-500">hERG {fixed(point.herg, 3)}</div>
                              </div>
                            );
                          }}
                        />
                        <ReferenceLine x={0.5} stroke="#3F3F46" strokeDasharray="4 4" />
                        <ReferenceLine y={0.3} stroke="#F43F5E" strokeDasharray="4 4" opacity={0.5} />
                        <Scatter data={chartPoints} name="Analogs">
                          {chartPoints.map((point) => (
                            <Cell key={point.name} fill={point.fill} />
                          ))}
                        </Scatter>
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="mt-2 flex items-center gap-4 font-mono text-[9px] text-zinc-600">
                    <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-safe" /> hERG low</span>
                    <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-amber" /> moderate</span>
                    <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-alert" /> high</span>
                  </div>
                </TabsContent>

                <TabsContent value="critique">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="max-w-xl text-[11px] leading-5 text-muted">
                      A free model reviews the top analogs with the same quantitative context used by the v1 page.
                    </p>
                    <Button size="sm" onClick={askCritic} disabled={critiquing || !preset}>
                      {critiquing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
                      {critiquing ? "Consulting fleet..." : "Ask the critic"}
                    </Button>
                  </div>
                  {critique && (
                    <div className="mt-4 rounded-lg border border-hairline bg-black/20 p-4">
                      <div className="flex items-center gap-2">
                        <Badge tone={critique.ok ? "accent" : "alert"}>
                          {critique.ok ? critique.provider_label ?? "free model" : "fleet unavailable"}
                        </Badge>
                        {critique.latency_ms != null && (
                          <span className="font-mono text-[9px] text-zinc-600">{critique.latency_ms} ms</span>
                        )}
                      </div>
                      <p className="mt-3 whitespace-pre-line text-xs leading-6 text-zinc-300">
                        {critique.ok ? critique.text : critique.error}
                      </p>
                    </div>
                  )}
                </TabsContent>
              </Tabs>
            </CardContent>
          </Card>
        </div>
      </div>

      <div className="flex items-center justify-between border-t border-hairline pt-4 font-mono text-[9px] text-zinc-600">
        <span>Research demo · predicted toxicity and docking are computational hypotheses.</span>
        <Link className="transition-colors hover:text-muted" to="/studio/disease-triage">
          Next: Disease Triage →
        </Link>
      </div>
    </div>
  );
}
