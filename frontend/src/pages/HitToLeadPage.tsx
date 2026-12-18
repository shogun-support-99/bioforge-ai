import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  ArrowUpDown,
  Atom,
  Bolt,
  ChevronDown,
  Crosshair,
  FlaskConical,
  Loader2,
  Pin,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trophy,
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
import { cleanMetrics, usePublishAgentContext } from "@/lib/agentContext";
import { BatchScreener } from "@/components/BatchScreener";
import { useLabBench, type BenchAddResult } from "@/context/LabBenchContext";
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
const PRESET_OPTIONS = [
  { label: "Gefitinib (EGFR)", smiles: "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1", target: "EGFR" },
  { label: "Erlotinib (EGFR)", smiles: "COc1cc2ncnc3c2ncnc3c2ccc(Cl)cc21", target: "EGFR" },
  { label: "Vemurafenib (BRAF)", smiles: "CC1=CC(=CC(=C1)C2=NC(=NC(=O)N2C3CC3)C(F)(F)F)OCCOC", target: "BRAF" },
  { label: "Nirmatrelvir (Mpro)", smiles: "CC(C)C1=NC(=NC(=O)N1C(C)C)C(C)C", target: "Mpro" },
];
const SORTABLE: { key: keyof Candidate; label: string }[] = [
  { key: "name", label: "Candidate" },
  { key: "transform", label: "Edit" },
  { key: "qed", label: "QED" },
  { key: "tox21", label: "Tox21" },
  { key: "herg", label: "hERG" },
  { key: "score", label: "Score" },
];

const R_GROUP_CHIPS = [
  { key: "fluoro", label: "+F", transform: "fluoro" },
  { key: "trifluoromethyl", label: "+CF3", transform: "trifluoromethyl" },
  { key: "hydroxy", label: "+OH", transform: "hydroxy" },
  { key: "methyl", label: "+CH3", transform: "methyl" },
  { key: "methoxy", label: "+OMe", transform: "methoxy" },
];


function AccessibleScatterPoint(props: any) {
  const data = props.payload ?? props;
  const name = String(data.name ?? props.name ?? "Candidate");
  const qed = typeof data.qed === "number" ? fixed(data.qed, 3) : "--";
  const tox21 = typeof data.tox21 === "number" ? fixed(data.tox21, 3) : "--";
  const radius = Math.max(3, Math.sqrt(Number(props.size ?? 64) / Math.PI));
  return (
    <>
      <title>{name + ", QED " + qed + ", Tox21 " + tox21}</title>
      <circle
        cx={props.cx}
        cy={props.cy}
        r={radius}
        fill={props.fill ?? "#3B82F6"}
        stroke={props.stroke ?? "transparent"}
        strokeWidth={props.strokeWidth ?? 0}
        fillOpacity={props.fillOpacity ?? 0.86}
      />
    </>
  );
}

function num(value: unknown, fallback = 0): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

export function HitToLeadPage() {
  const location = useLocation();
  const navigate = useNavigate();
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
  const [presetOpen, setPresetOpen] = useState(false);
  const [sortKey, setSortKey] = useState<keyof Candidate>("score");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [inspection, setInspection] = useState<HitInspectResponse | null>(null);
  const [inspectLoading, setInspectLoading] = useState(false);
  const [inspectError, setInspectError] = useState<string | null>(null);
  const [activeTransform, setActiveTransform] = useState<string | null>(null);
  const [editHistory, setEditHistory] = useState<{ smiles: string; label: string; qedDelta: number; logpDelta: number; saDelta: number }[]>([]);
  const [smilesInput, setSmilesInput] = useState("");
  const [smilesError, setSmilesError] = useState<string | null>(null);
  const [screenMode, setScreenMode] = useState<"single" | "batch">("single");
  const [pinNotice, setPinNotice] = useState<string | null>(null);
  const [paretoFilter, setParetoFilter] = useState(false);
  const inspectSeq = useRef(0);
  const firstSelection = useRef(true);
  const pinTimer = useRef<number | null>(null);
  const bench = useLabBench();

  async function loadPreset() {
    setLoading(true);
    setError(null);
    try {
      const data = await api.hitToLeadPreset();
      const bundle = data.bundle;
      setPreset(data);
      const requestedTarget = new URLSearchParams(location.search).get("target")?.trim().toUpperCase();
      const canonicalTargets: Record<string, string> = { EGFR: "EGFR", BRAF: "BRAF", MPRO: "Mpro" };
      setTarget((requestedTarget && canonicalTargets[requestedTarget]) || bundle.target || "EGFR");
      setSeed(bundle.seed_smiles || DEFAULT_SMILES);
      setCount(Math.max(5, Math.min(15, bundle.candidates.length)));
      setSelected(bundle.top_candidate?.name ?? bundle.candidates[0]?.name ?? null);
      setDock(bundle.top_dock ?? null);
      setDockName(bundle.top_candidate?.name ?? null);
      setCritique(null);
      const seedSmiles = bundle.seed_smiles || DEFAULT_SMILES;
      setSmilesInput(seedSmiles);
      setEditHistory([]);
      void runInspection(
        seedSmiles,
        PRESET_OPTIONS.find((option) => option.smiles === seedSmiles)?.label.split(" (")[0] ?? "Seed ligand",
        null
      );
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

  usePublishAgentContext(
    {
      route: location.pathname,
      active_smiles: inspection?.smiles ?? seed,
      active_metrics: cleanMetrics({
        qed: inspection?.properties.qed,
        sa_score: inspection?.sa_score,
        pains: inspection?.pains.length,
        herg_risk: inspection?.admet.herg,
        tox21: inspection?.admet.tox21,
        mw: inspection?.properties.mw,
      }),
      active_target: target,
      active_name:
        inspection?.name ||
        PRESET_OPTIONS.find((option) => option.smiles === seed)?.label.split(" (")[0],
    },
    [location.pathname, inspection, seed, target]
  );

  async function runInspection(smiles: string, name?: string, transformKey: string | null = null) {
    if (!smiles) return;
    const seq = ++inspectSeq.current;
    setInspectLoading(true);
    setInspectError(null);
    try {
      const theme = document.documentElement.classList.contains("dark") ? "dark" : "light";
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
    if (!selectedRow?.smiles) return;
    if (firstSelection.current) {
      firstSelection.current = false;
      return;
    }
    void runInspection(selectedRow.smiles, selectedRow.name, null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedRow?.smiles]);

  useEffect(() => {
    if (!preset) return;
    const params = new URLSearchParams(location.search);
    const smiles = params.get("smiles");
    if (!smiles) return;
    setSmilesInput(smiles);
    void runInspection(smiles, params.get("name") ?? "BioAgent ligand", null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [preset, location.search]);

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
    setActiveTransform(null);
  }

  async function handleSmilesSubmit(e: React.FormEvent) {
    e.preventDefault();
    const smiles = smilesInput.trim();
    if (!smiles) return;
    setSmilesError(null);
    try {
      const theme = document.documentElement.classList.contains("dark") ? "dark" : "light";
      const data = await api.hitToLeadInspect({ smiles, theme });
      setInspection(data);
      setSmilesInput(data.smiles);
      setActiveTransform(null);
      // Add to edit history
      const prev = inspection;
      if (prev && prev.properties) {
        const qedDelta = data.properties.qed - prev.properties.qed;
        const logpDelta = data.properties.logp - prev.properties.logp;
        const saDelta = (data.sa_score ?? 0) - (prev.sa_score ?? 0);
        setEditHistory((h) => [
          {
            smiles: data.smiles,
            label: "Custom SMILES",
            qedDelta,
            logpDelta,
            saDelta,
          },
          ...h.slice(0, 9),
        ]);
      }
      setInspection(data);
    } catch (exc) {
      setSmilesError(exc instanceof Error ? exc.message : "Invalid SMILES");
    }
  }

  async function applyRGroupChip(transform: string, label: string) {
    if (!inspection?.smiles) return;
    const prevInspection = inspection;
    await runInspection(inspection.smiles, "Live edit", transform);
    // Wait for inspection to update, then add to history
    setTimeout(() => {
      if (inspection && prevInspection && inspection.properties && prevInspection.properties) {
        const qedDelta = inspection.properties.qed - prevInspection.properties.qed;
        const logpDelta = inspection.properties.logp - prevInspection.properties.logp;
        const saDelta = (inspection.sa_score ?? 0) - (prevInspection.sa_score ?? 0);
        setEditHistory((h) => [
          { smiles: inspection.smiles, label, qedDelta, logpDelta, saDelta },
          ...h.slice(0, 9),
        ]);
      }
    }, 300);
  }

    // resetInspection declared above


    // rows and selectedRow declared at component top level


  const seedMetrics = (preset?.bundle.seed ?? {}) as { qed?: number; mw?: number; tox21?: number; herg?: number };
  const fdaMatches = inspection?.closest_fda_drugs ?? [];
  const closestFda = fdaMatches[0] ?? null;

  function showPinNotice(result: BenchAddResult, name: string) {
    const message =
      result === "added"
        ? "Pinned " + name + " · Bench (" + Math.min(5, bench.count + 1) + "/5)"
        : result === "duplicate"
          ? name + " is already on the bench"
          : "Bench is full · remove a candidate to pin another";
    setPinNotice(message);
    if (pinTimer.current) window.clearTimeout(pinTimer.current);
    pinTimer.current = window.setTimeout(() => setPinNotice(null), 3200);
  }

  function pinInspection() {
    if (!inspection?.smiles) return;
    const result = bench.addEntry({
      name: inspection.name || "Ligand",
      smiles: inspection.smiles,
      qed: inspection.properties.qed,
      mw: inspection.properties.mw,
      logp: inspection.properties.logp,
      sa_score: inspection.sa_score,
      pains_count: inspection.pains.length,
      brenk_count: inspection.brenk.length,
      tox21: inspection.admet.tox21,
      herg: inspection.admet.herg,
      closest_fda_drug: fdaMatches[0]?.name ?? null,
      closest_fda_tanimoto: fdaMatches[0]?.tanimoto ?? null,
      transform: activeTransform,
    });
    showPinNotice(result, inspection.name || "Ligand");
  }

  function pinCandidate(row: Candidate) {
    const result = bench.addEntry({
      name: row.name,
      smiles: row.smiles,
      qed: row.qed,
      mw: row.mw,
      logp: row.logp,
      sa_score: typeof row.sa_score === "number" ? row.sa_score : null,
      pains_count: typeof row.pains_count === "number" ? row.pains_count : null,
      brenk_count: typeof row.brenk_count === "number" ? row.brenk_count : null,
      tox21: row.tox21,
      herg: row.herg,
      closest_fda_drug: null,
      closest_fda_tanimoto: null,
      transform: row.transform,
    });
    showPinNotice(result, row.name);
  }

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

  

  const chartPoints = rows.map((row) => ({
    ...row,
    fill: row.herg > 0.6 ? "#E11D48" : row.herg > 0.3 ? "#D97706" : "#10B981",
  }));

  const ranking = [...rows].sort((a, b) => b.score - a.score).slice(0, 6);
  const workbenchPoints = rows.map((row) => ({
    ...row,
    current: false,
    fill: row.herg > 0.6 ? "#E11D48" : row.herg > 0.3 ? "#D97706" : "#10B981",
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
      fill: "#3B82F6",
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


  if (loading && !preset) {
    return (
      <div className="grid min-h-[60vh] place-items-center">
        <div className="flex items-center gap-3 font-mono text-[10px] uppercase tracking-[0.2em] text-muted">
          <Loader2 className="h-4 w-4 animate-spin text-accent-strong" /> Loading EGFR showcase
        </div>
      </div>
    );
  }

  return (
    <div className="workstation-page space-y-4" data-testid="hit-to-lead-cockpit">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="eyebrow">Module 01 · Screening</span>
          <h1 className="text-lg font-semibold tracking-tight md:text-xl">Hit-to-Lead Lab</h1>
          <Badge tone="accent">
            <FlaskConical className="h-3 w-3" /> EGFR / Gefitinib
          </Badge>
        </div>
        <div data-testid="hit-to-lead-toolbar" className="flex flex-wrap items-center gap-1.5">
          <div className="flex items-center rounded-lg border border-hairline bg-elevated p-0.5 text-[11px] font-semibold">
            <button
              type="button"
              data-testid="mode-single"
              onClick={() => setScreenMode("single")}
              className={cn(
                "rounded-md px-3 py-1.5 transition-colors",
                screenMode === "single" ? "bg-accent text-accent-foreground" : "text-muted hover:text-ink"
              )}
            >
              Single
            </button>
            <button
              type="button"
              data-testid="mode-batch"
              onClick={() => setScreenMode("batch")}
              className={cn(
                "rounded-md px-3 py-1.5 transition-colors",
                screenMode === "batch" ? "bg-accent text-accent-foreground" : "text-muted hover:text-ink"
              )}
            >
              Batch 25
            </button>
          </div>
          <div className="relative">
            <Button variant="secondary" size="sm" onClick={() => setPresetOpen(!presetOpen)}>
              <ChevronDown className="h-3.5 w-3.5 mr-1.5" /> Preset
            </Button>
            {presetOpen && (
              <div className="absolute right-0 top-full z-50 mt-1 w-56 rounded-lg border border-hairline bg-panel p-1 shadow-xl">
                {PRESET_OPTIONS.map((p) => (
                  <button
                    key={p.label}
                    type="button"
                    onClick={() => {
                      setTarget(p.target);
                      setSeed(p.smiles);
                      setSmilesInput(p.smiles);
                      void runInspection(p.smiles, p.label, null);
                      setPresetOpen(false);
                    }}
                    className="w-full rounded-md px-3 py-2 text-left text-[11px] font-medium text-muted transition-colors hover:bg-accent/10 hover:text-accent-strong"
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            )}
          </div>
          <Button size="sm" onClick={runPipeline} disabled={running}>
            {running ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {running ? "Running..." : "Run pipeline"}
          </Button>
        </div>
      </header>

      {error && (
        <div className="rounded-lg border border-alert/30 bg-alert/10 px-3 py-2 text-xs text-alert">{error}</div>
      )}

      {screenMode === "batch" ? (
        <BatchScreener
          onPin={(row) => {
            const result = bench.addEntry({
              name: row.name,
              smiles: row.smiles,
              qed: row.qed,
              mw: row.mw,
              logp: row.logp,
              sa_score: row.sa_score,
              pains_count: row.pains_count,
              brenk_count: row.brenk_count,
              tox21: row.tox21,
              herg: row.herg,
              closest_fda_drug: row.closest_fda_drug,
              closest_fda_tanimoto: row.closest_fda_tanimoto,
              transform: null,
            });
            showPinNotice(result, row.name);
            return result;
          }}
          onInspect={(smiles, name) => {
            setScreenMode("single");
            setSmilesInput(smiles);
            setSmilesError(null);
            void runInspection(smiles, name, null);
          }}
        />
      ) : (
        <div className="grid grid-cols-12 gap-3">
          <div className="col-span-12 space-y-3 xl:col-span-7">
            <Mol2DCard
              data={inspection}
              loading={inspectLoading}
              error={inspectError}
              activeTransform={activeTransform}
              onTransform={applyRGroup}
              onReset={resetInspection}
              onRevertHistory={(smiles, label) => {
                setSmilesInput(smiles);
                setSmilesError(null);
                void runInspection(smiles, label, null);
              }}
              onCopy={() => {
                if (inspection?.smiles) void navigator.clipboard?.writeText(inspection.smiles);
              }}
              editHistory={editHistory}
              smilesInput={smilesInput}
              setSmilesInput={setSmilesInput}
              smilesError={smilesError}
              onSmilesSubmit={handleSmilesSubmit}
              onRGroupChip={applyRGroupChip}
              rGroupChips={R_GROUP_CHIPS}
            />

            <Card data-testid="fda-match-card">
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-2">
                    <ShieldCheck className="h-3.5 w-3.5 text-accent-strong" /> Closest FDA Drug
                  </span>
                  <span className="font-mono text-[9px] font-normal text-muted">Morgan r=2 · 2048</span>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                <div data-testid="closest-fda" className="flex items-center justify-between gap-3 rounded-lg border border-hairline bg-canvas/60 p-2.5">
                  <div className="min-w-0">
                    <div className="truncate text-sm font-semibold text-ink">
                      {closestFda?.name ?? (inspectLoading ? "Matching..." : "--")}
                    </div>
                    <div className="mt-0.5 truncate text-[10px] text-muted">
                      {closestFda?.drug_class ?? "Awaiting inspection"}
                    </div>
                  </div>
                  {closestFda && <Badge tone="accent">{closestFda.tanimoto.toFixed(2)}</Badge>}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="flex flex-1 flex-wrap gap-x-3 gap-y-1 font-mono text-[9px]">
                    {fdaMatches.slice(0, 3).map((match) => (
                      <span key={match.name} className="inline-flex items-center gap-1">
                        <span className="truncate text-muted">{match.name}</span>
                        <span className="text-ink">{match.tanimoto.toFixed(2)}</span>
                      </span>
                    ))}
                  </div>
                  <Button
                    variant="secondary"
                    size="sm"
                    data-testid="pin-bench"
                    onClick={pinInspection}
                    disabled={!inspection && !selectedRow}
                    title="Pin the active molecule to the Lab Bench"
                    className="h-7 px-2 text-[10px]"
                  >
                    <Pin className="h-3 w-3" /> Pin
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    data-testid="check-fda-safety"
                    onClick={() => {
                      if (!closestFda) return;
                      navigate("/studio/drug-safety?drug=" + encodeURIComponent(closestFda.name));
                    }}
                    disabled={!closestFda}
                    className="h-7 px-2 text-[10px]"
                  >
                    FDA Safety →
                  </Button>
                </div>
                <div className="border-t border-hairline pt-2">
                  <div className="eyebrow">Bemis–Murcko scaffold</div>
                  <div className="mt-1 break-all font-mono text-[9px] leading-4 text-muted">
                    {inspection?.murcko_scaffold_smiles ?? "--"}
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="col-span-12 xl:col-span-5">
            <Card className="h-full" data-testid="hit-to-lead-tabs">
              <CardContent className="pt-4">
                <Tabs defaultValue="derivatives">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <TabsList>
                      <TabsTrigger value="derivatives">Derivatives</TabsTrigger>
                      <TabsTrigger value="pose">3D Pose</TabsTrigger>
                      <TabsTrigger value="scatter">QED vs Tox21</TabsTrigger>
                    </TabsList>
                    <span className="font-mono text-[8px] uppercase tracking-[0.1em] text-muted">
                      {rows.length} analogs · one server update
                    </span>
                  </div>

                  <TabsContent value="derivatives">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-muted">Ranked R-group edits</span>
                      <label className="flex items-center gap-1.5 font-mono text-[9px] text-muted">
                        Top N
                        <select
                          aria-label="Analog count"
                          value={count}
                          onChange={(event) => setCount(Number(event.target.value))}
                          className="rounded border border-hairline bg-canvas/60 px-1.5 py-0.5 text-[10px] text-ink focus:outline-none"
                        >
                          {[5, 8, 10, 12, 15].map((value) => (
                            <option key={value} value={value}>{value}</option>
                          ))}
                        </select>
                      </label>
                    </div>
                    <div className="mt-2 overflow-x-auto" tabIndex={0} role="region" aria-label="Scrollable derivative ranking">
                      <table className="w-full min-w-[430px] border-collapse text-left">
                        <thead>
                          <tr className="border-y border-hairline bg-canvas/60">
                            {(["name", "qed", "tox21", "score", "pareto"] as (keyof Candidate | "pareto")[]).map((key) => (
                              <th key={String(key)} className="px-2 py-1.5">
                                <button
                                  type="button"
                                  onClick={() => toggleSort(key)}
                                  className="flex items-center gap-1 font-mono text-[8px] uppercase tracking-[0.12em] text-muted transition-colors hover:text-ink"
                                >
                                  {key === "name" ? "Candidate" : key === "pareto" ? "Pareto" : String(key).toUpperCase()}
                                  {key !== "pareto" && <ArrowUpDown className="h-2.5 w-2.5 opacity-50" />}
                                </button>
                              </th>
                            ))}
                            <th className="px-2 py-1.5 font-mono text-[8px] uppercase tracking-[0.12em] text-muted">Bench</th>
                          </tr>
                        </thead>
                        <tbody>
                          {sorted.filter((row) => !paretoFilter || row.is_pareto_optimal).map((row) => (
                            <tr
                              key={row.name}
                              onClick={() => setSelected(row.name)}
                              className={cn(
                                "cursor-pointer border-b border-hairline/60 text-[10px] transition-colors hover:bg-canvas/60",
                                selected === row.name && "bg-accent/[0.06]"
                              )}
                            >
                              <td className="px-2 py-1.5">
                                <div className="font-medium text-ink">{row.name}</div>
                                <div className="font-mono text-[8px] text-muted">{row.transform}</div>
                              </td>
                              <td className="px-2 py-1.5 font-mono text-accent-strong">{fixed(row.qed, 3)}</td>
                              <td className={cn("px-2 py-1.5 font-mono", row.tox21 > 0.5 ? "text-alert" : "text-safe")}>
                                {pct(row.tox21, 0)}
                              </td>
                              <td className="px-2 py-1.5 font-mono font-medium text-ink">{fixed(row.score, 3)}</td>
                              <td className="px-2 py-1.5">
                                {row.is_pareto_optimal && (
                                  <span className="inline-flex items-center gap-1 rounded-full border border-accent/30 bg-accent/10 px-1.5 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] text-accent-strong">
                                    <Trophy className="h-2.5 w-2.5" /> Optimal
                                  </span>
                                )}
                              </td>
                              <td className="px-2 py-1.5">
                                <button
                                  type="button"
                                  data-testid="pin-row"
                                  onClick={(event) => {
                                    event.stopPropagation();
                                    pinCandidate(row);
                                  }}
                                  title="Pin to Lab Bench"
                                  className="grid h-6 w-6 place-items-center rounded border border-hairline text-muted transition-colors hover:text-accent-strong"
                                >
                                  <Pin className="h-3 w-3" />
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="mt-2 font-mono text-[8px] text-muted">
                      Click a row to sync the 2D workbench, FDA match and receipt. {chemblLine}
                    </p>
                  </TabsContent>

                  <TabsContent value="pose">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                        {dockName ?? selectedRow?.name ?? "Selected analog"} · 2ITY pocket
                      </span>
                      {selectedRow && (
                        <Button variant="secondary" size="sm" onClick={dockSelected} disabled={docking} className="h-7 px-2 text-[10px]">
                          {docking ? <Loader2 className="h-3 w-3 animate-spin" /> : <Crosshair className="h-3 w-3" />}
                          {docking ? "Docking..." : "Dock"}
                        </Button>
                      )}
                    </div>
                    <MolViewer3D
                      pdb={preset?.protein_pdb ?? ""}
                      sdf={dock?.ok ? String(dock.poses_sdf ?? dock.top_pose_sdf ?? "") : null}
                      height={360}
                      highlightResi={790}
                      highlightLabel="T790 gatekeeper"
                      title={(dockName ?? selectedRow?.name ?? "2ITY") + " · docked pose"}
                      meta={
                        dock?.ok
                          ? "2ITY ATP pocket · " + String(dock.engine ?? "vina").toUpperCase() + " " + fixed(num(dock.scores?.[0]), 2) + " kcal/mol"
                          : "2ITY · apo ATP pocket"
                      }
                      className="mt-2"
                    />
                  </TabsContent>

                  <TabsContent value="scatter">
                    <div className="h-[330px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <ScatterChart margin={{ top: 8, right: 12, bottom: 4, left: -12 }}>
                          <CartesianGrid stroke="var(--bf-border)" strokeDasharray="3 3" />
                          <XAxis
                            type="number"
                            dataKey="tox21"
                            name="Tox21"
                            domain={[0, 1]}
                            tick={{ fill: "var(--bf-muted)", fontSize: 9 }}
                            stroke="var(--bf-border)"
                          />
                          <YAxis
                            type="number"
                            dataKey="qed"
                            name="QED"
                            domain={[0, 1]}
                            tick={{ fill: "var(--bf-muted)", fontSize: 9 }}
                            stroke="var(--bf-border)"
                          />
                          <Tooltip
                            content={({ active, payload }) => {
                              if (!active || !payload?.length) return null;
                              const point = payload[0].payload as Candidate & { current?: boolean };
                              return (
                                <div className="rounded-lg border border-hairline bg-panel px-3 py-2 text-[10px] shadow-xl">
                                  <div className="font-medium text-ink">{point.current ? "Live edit" : point.name}</div>
                                  <div className="mt-1 font-mono text-muted">QED {fixed(point.qed, 3)}</div>
                                  <div className="font-mono text-muted">Tox21 {fixed(point.tox21, 3)}</div>
                                  <div className="font-mono text-muted">SA {point.sa_score == null ? "--" : fixed(point.sa_score, 1)}</div>
                                </div>
                              );
                            }}
                          />
                          <ReferenceLine x={0.3} stroke="var(--bf-muted)" strokeDasharray="4 4" />
                          <ReferenceLine y={0.5} stroke="var(--bf-muted)" strokeDasharray="4 4" />
                          <Scatter data={workbenchPoints} name="Derivatives" shape={<AccessibleScatterPoint />}>
                            {workbenchPoints.map((point, index) => (
                              <Cell
                                key={String(point.name) + index}
                                fill={point.fill}
                                stroke={point.current ? "#3B82F6" : "transparent"}
                                strokeWidth={point.current ? 2 : 0}
                              />
                            ))}
                          </Scatter>
                        </ScatterChart>
                      </ResponsiveContainer>
                    </div>
                    <div className="mt-1 flex items-center justify-between font-mono text-[9px] text-muted">
                      <span className="flex items-center gap-1.5">
                        <span className="h-1.5 w-1.5 rounded-full bg-accent" /> live edit
                      </span>
                      <span>QED ↑ · Tox21 ↓</span>
                    </div>
                  </TabsContent>
                </Tabs>
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      <Card className="border-dashed">
        <CardContent className="flex flex-wrap items-center justify-between gap-2 py-2.5">
          <div className="flex items-center gap-2 font-mono text-[9px] text-muted">
            <ShieldCheck className="h-3.5 w-3.5 text-safe" />
            <span>
              {inspection
                ? "Unified inspection · " + inspection.elapsed_ms + " ms · " + (inspection as any).compute_engine
                : "Unified inspection ready"}
            </span>
            {inspection && (inspection as any).receipt?.hash ? (
              <span className="hidden truncate text-[8px] md:inline">{(inspection as any).receipt.hash.slice(0, 19)}…</span>
            ) : null}
          </div>
          <span className="font-mono text-[8px] uppercase tracking-[0.12em] text-muted">
            {selectedRow ? "Active · " + selectedRow.name : "No analog selected"}
          </span>
        </CardContent>
      </Card>

      {pinNotice && (
        <div
          data-testid="pin-notice"
          role="status"
          aria-live="polite"
          className="fixed bottom-16 right-4 z-[120] rounded-full border border-safe/40 bg-panel px-3.5 py-2 font-mono text-[10px] text-safe shadow-2xl"
        >
          {pinNotice}
        </div>
      )}

      <div className="flex items-center justify-between border-t border-hairline pt-3 font-mono text-[9px] text-muted">
        <span>Research demo · predicted toxicity and docking are computational hypotheses.</span>
        <Link className="transition-colors hover:text-muted" to="/studio/disease-triage">
          Next: Disease Triage →
        </Link>
      </div>
    </div>
  );
}
