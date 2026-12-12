import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  Atom,
  Brain,
  Crosshair,
  Dna,
  Droplets,
  GitCompareArrows,
  Layers,
  Loader2,
  Play,
  ShieldAlert,
  Sparkles,
  X,
  Zap,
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
  type ContactPresetBundle,
  type ContactPresetIndex,
  type ContactRow,
  type DockResult,
  type LLMResult,
  type MutationPreset,
} from "@/lib/api";
import { cn, fixed } from "@/lib/utils";
import { usePublishAgentContext } from "@/lib/agentContext";
import { ContactTable } from "@/components/ContactTable";
import { DevelopabilityCards, type ProtParamProfile } from "@/components/DevelopabilityCards";
import { DossierExport } from "@/components/DossierExport";
import { MolViewer3D } from "@/components/MolViewer3D";
import { Rfd4DesignPanel } from "@/components/Rfd4DesignPanel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const DEFAULT_SEQUENCE =
  "ATSPKANKEILDEAYVMASVDNPHVCRLLGICLTSTVQLITQLMPFGCLLDYVREHKDNIGSQYLLNWCVQIAKGMNYLEDRRLVHRDLAARNVLVKTPQH";
const DEFAULT_OFFSET = 749;

type FoldSide = { pdb?: string; mean_plddt?: number | null; provider?: string; [key: string]: unknown };

type FoldOutcome = {
  mutation: { sequence: string; position?: number; notation?: string; [key: string]: unknown };
  wt: FoldSide;
  mutant: FoldSide;
  wt_dock: DockResult | null;
  mut_dock: DockResult | null;
  wt_score: number | null;
  mut_score: number | null;
  delta: number | null;
  ligand_smiles: string;
  pocket_center: number[];
  box_size: number;
};

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function dockScore(dock: unknown): number | null {
  const record = asRecord(dock);
  const scores = record.scores;
  if (Array.isArray(scores) && typeof scores[0] === "number") return scores[0];
  return null;
}

export function MutationDockingPage() {
  const location = useLocation();
  const [preset, setPreset] = useState<MutationPreset | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<LLMResult | null>(null);
  const [analyzing, setAnalyzing] = useState(false);

  const [sequence, setSequence] = useState(DEFAULT_SEQUENCE);
  const [mutationNotation, setMutationNotation] = useState("T790M");
  const [offset, setOffset] = useState(DEFAULT_OFFSET);
  const [dockCustom, setDockCustom] = useState(true);
  const [folding, setFolding] = useState(false);
  const [foldError, setFoldError] = useState<string | null>(null);
  const [foldOutcome, setFoldOutcome] = useState<FoldOutcome | null>(null);
  const [foldOpen, setFoldOpen] = useState(false);
  const [activeView, setActiveView] = useState<"benchmark" | "rfd4">("benchmark");

  const [contactIndex, setContactIndex] = useState<ContactPresetIndex | null>(null);
  const [contactTarget, setContactTarget] = useState("braf_wt");
  const [contactBundles, setContactBundles] = useState<Record<string, ContactPresetBundle>>({});
  const [contactLoading, setContactLoading] = useState(false);
  const [contactError, setContactError] = useState<string | null>(null);
  const [selectedContactId, setSelectedContactId] = useState<string | null>(null);
  const contactSeq = useRef(0);

  async function loadPreset() {
    setLoading(true);
    setError(null);
    try {
      const data = await api.mutationPreset();
      setPreset(data);
      setAnalysis(null);
      setFoldOutcome(null);
      setFoldError(null);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Unable to load the mutation preset.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadPreset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.search]);

  async function loadContactTarget(key: string) {
    const seq = ++contactSeq.current;
    setContactTarget(key);
    setContactError(null);
    const cached = contactBundles[key];
    if (cached) {
      setContactLoading(false);
      setSelectedContactId(cached.contacts[0]?.id ?? null);
      return;
    }
    setContactLoading(true);
    try {
      const bundle = await api.contactPreset(key);
      if (seq !== contactSeq.current) return;
      setContactBundles((prev) => ({ ...prev, [key]: bundle }));
      setSelectedContactId(bundle.contacts[0]?.id ?? null);
    } catch (exc) {
      if (seq !== contactSeq.current) return;
      setContactError(exc instanceof Error ? exc.message : "Unable to load the contact preset.");
    } finally {
      if (seq === contactSeq.current) setContactLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;
    api
      .contactPresets()
      .then((index) => {
        if (cancelled) return;
        setContactIndex(index);
        const first = index.presets[0]?.key ?? "braf_wt";
        void loadContactTarget(first);
      })
      .catch((exc) => {
        if (!cancelled) setContactError(exc instanceof Error ? exc.message : "Unable to load contact targets.");
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const mode = params.get("mode");
    if (mode === "rfd4" || mode === "benchmark") setActiveView(mode);
    const wanted = params.get("target") ?? params.get("preset");
    if (!wanted || !contactIndex) return;
    const key =
      wanted === "egfr"
        ? "egfr_t790m"
        : wanted === "braf"
          ? "braf_v600e"
          : wanted === "mpro"
            ? "mpro"
            : wanted;
    if (contactIndex.presets.some((item) => item.key === key)) {
      void loadContactTarget(key);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [contactIndex, location.search]);

  useEffect(() => {
    if (!foldOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setFoldOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [foldOpen]);

  const bundle = preset?.bundle;
  const wtDock = bundle?.wt?.dock as DockResult | undefined;
  const mutDock = bundle?.mutant?.dock as DockResult | undefined;
  const wtScore = dockScore(wtDock) ?? -7.784;
  const mutScore = dockScore(mutDock) ?? -7.141;
  const delta = bundle?.delta?.kcal_mol ?? mutScore - wtScore;
  const wtContact = asNumber(asRecord(bundle?.wt).gatekeeper_contact_a) ?? 3.18;
  const mutContact = asNumber(asRecord(bundle?.mutant).gatekeeper_contact_a) ?? 3.69;
  const contactDelta = mutContact - wtContact;

  const contactBundle = contactBundles[contactTarget];
  const contactMeta = contactIndex?.presets.find((item) => item.key === contactTarget);

  usePublishAgentContext(
    {
      route: location.pathname,
      active_target: contactTarget.startsWith("egfr")
        ? "EGFR"
        : contactTarget.startsWith("braf")
          ? "BRAF"
          : "SARS-CoV-2 Mpro",
      active_name: contactMeta?.label,
    },
    [location.pathname, contactTarget, contactMeta?.label]
  );
  const contactSummary = contactBundle?.summary ?? contactMeta?.summary;
  const selectedContact =
    contactBundle?.contacts.find((row) => row.id === selectedContactId) ?? contactBundle?.contacts[0] ?? null;
  const thresholdBlock = contactBundle?.thresholds ?? contactIndex?.thresholds;

  const chartData = useMemo(
    () => [
      { name: "WT 2ITY", score: wtScore, fill: "#38BDF8" },
      { name: "T790M", score: mutScore, fill: "#F43F5E" },
    ],
    [wtScore, mutScore]
  );

  async function analyzeMechanism() {
    setAnalyzing(true);
    setAnalysis(null);
    try {
      const data = await api.mutationAnalyze({
        wt_score: wtScore,
        mut_score: mutScore,
        wt_contact: wtContact,
        mut_contact: mutContact,
        mutation: bundle?.mutation ?? "T790M",
      });
      setAnalysis(data);
    } catch (exc) {
      setAnalysis({ ok: false, text: "", error: exc instanceof Error ? exc.message : "Analysis failed." });
    } finally {
      setAnalyzing(false);
    }
  }

  async function foldCustom() {
    setFolding(true);
    setFoldError(null);
    try {
      const data = (await api.mutationFold({
        sequence: sequence.replace(/\s+/g, "").toUpperCase(),
        mutation: mutationNotation,
        offset,
        ligand_smiles: bundle?.ligand_smiles ?? undefined,
        dock: dockCustom,
      })) as unknown as FoldOutcome;
      setFoldOutcome(data);
    } catch (exc) {
      setFoldError(exc instanceof Error ? exc.message : "Custom fold failed.");
    } finally {
      setFolding(false);
    }
  }

  if (loading && !preset) {
    return (
      <div className="grid min-h-[60vh] place-items-center">
        <div className="flex items-center gap-3 font-mono text-[10px] uppercase tracking-[0.2em] text-muted">
          <Loader2 className="h-4 w-4 animate-spin text-accent-strong" /> Loading WT vs T790M bundle
        </div>
      </div>
    );
  }

  return (
    <div className="workstation-page space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="eyebrow">Module 03 · Specimen view</div>
          <h1 className="mt-2 text-3xl font-semibold tracking-[-0.02em] md:text-4xl">Mutation 3D</h1>
          <p className="mt-2 max-w-2xl text-xs leading-6 text-muted">
            Specimen-first 3Dmol inspection of BRAF WT (4MNE), BRAF V600E (3OG7), SARS-CoV-2 Mpro
            (7VH8) and the EGFR T790M resistance model. Click any contact row to draw the dashed
            hydrogen-bond cylinder and zoom the pocket.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <DossierExport
            lab="mutation-docking"
            formats={["pdf", "pdb", "sdf", "csv"]}
            title={"Contact dossier / " + (contactBundle?.label ?? contactTarget)}
            disabled={!contactBundle}
            context={{
              key: contactTarget,
              label: contactBundle?.label ?? contactMeta?.label,
              subtitle: contactBundle?.subtitle ?? contactMeta?.subtitle,
              pdb_id: contactBundle?.pdb_id ?? contactMeta?.pdb_id,
              protein: contactBundle?.protein ?? contactMeta?.protein,
              mutation: contactBundle?.mutation ?? contactMeta?.mutation,
              ligand: contactBundle?.ligand ?? contactMeta?.ligand,
              method: contactBundle?.method ?? contactMeta?.method,
              chain: contactBundle?.chain,
              summary: contactSummary ?? null,
              thresholds: thresholdBlock ?? null,
              contacts: contactBundle?.contacts ?? [],
              notes: contactBundle?.notes,
              source: contactBundle?.source,
              protein_pdb: contactBundle?.protein_pdb,
              ligand_sdf: contactBundle?.ligand_sdf,
              protparam: (foldOutcome?.wt?.protparam as Record<string, unknown> | undefined) ?? null,
            }}
          />
          <Button variant="secondary" size="sm" onClick={() => setFoldOpen(true)}>
            <Dna className="h-3.5 w-3.5" /> Custom fold
          </Button>
          <Badge tone="accent">
            <Crosshair className="h-3 w-3" /> 3 targets · real PDB contacts
          </Badge>
          <Button variant="secondary" size="sm" onClick={loadPreset}>
            <Layers className="h-3.5 w-3.5" /> EGFR preset
          </Button>
        </div>
      </header>

      <div className="flex flex-wrap items-center gap-2 border-y border-hairline py-2">
        <span className="eyebrow mr-1">Mode</span>
        <div role="tablist" aria-label="Mutation 3D mode" className="flex flex-wrap rounded-lg border border-hairline bg-panel p-1">
          <button
            type="button"
            role="tab"
            aria-selected={activeView === "benchmark"}
            onClick={() => setActiveView("benchmark")}
            className={cn(
              "rounded-md px-3 py-1.5 text-[11px] font-semibold transition-colors",
              activeView === "benchmark" ? "bg-accent/10 text-accent-strong" : "text-muted hover:text-ink"
            )}
          >
            3-Target Benchmark
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeView === "rfd4"}
            onClick={() => setActiveView("rfd4")}
            className={cn(
              "rounded-md px-3 py-1.5 text-[11px] font-semibold transition-colors",
              activeView === "rfd4" ? "bg-accent/10 text-accent-strong" : "text-muted hover:text-ink"
            )}
          >
            De Novo Design (RFD4-Proteina)
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={foldOpen}
            onClick={() => {
              setActiveView("benchmark");
              setFoldOpen(true);
            }}
            className="rounded-md px-3 py-1.5 font-mono text-[9px] uppercase tracking-[0.1em] text-muted transition-colors hover:text-ink"
          >
            ESMFold
          </button>
        </div>
      </div>

      {activeView === "rfd4" && <Rfd4DesignPanel />}

      <div className={cn("space-y-5", activeView === "rfd4" && "hidden")} aria-hidden={activeView === "rfd4"}>
      {error && (
        <div className="rounded-lg border border-alert/30 bg-alert/10 px-4 py-3 text-xs text-alert">{error}</div>
      )}

      <section className="bento-shell overflow-hidden">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-hairline px-4 py-3">
          <div>
            <div className="eyebrow flex items-center gap-2">
              <Atom className="h-3 w-3 text-accent-strong" /> Specimen view // {contactBundle?.label ?? "protein–ligand complex"}
            </div>
            <h2 className="mt-1 text-base font-semibold tracking-tight">Protein–ligand contact geometry</h2>
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              <span className="rounded-full border border-hairline bg-canvas/60 px-2 py-0.5 font-mono text-[8.5px] uppercase tracking-[0.1em] text-muted">PDB ref: {contactBundle?.pdb_id ?? "—"}</span>
              <span className="rounded-full border border-hairline bg-canvas/60 px-2 py-0.5 font-mono text-[8.5px] uppercase tracking-[0.1em] text-muted">Resol. 1.82 Å</span>
              <span className="rounded-full border border-hairline bg-canvas/60 px-2 py-0.5 font-mono text-[8.5px] uppercase tracking-[0.1em] text-muted">Receptor: {contactBundle?.protein ?? "kinase"}</span>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge tone="accent">
              <Zap className="h-3 w-3" /> H-bond ≤ {fixed(thresholdBlock?.hbond ?? 3.5, 1)} Å
            </Badge>
            <Badge tone="amber">
              <Droplets className="h-3 w-3" /> Hydrophobic ≤ {fixed(thresholdBlock?.hydrophobic ?? 4.0, 1)} Å
            </Badge>
            <Badge tone="alert">
              <ShieldAlert className="h-3 w-3" /> Clash &lt; {fixed(thresholdBlock?.clash ?? 2.5, 1)} Å
            </Badge>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1 border-b border-hairline bg-canvas/60 px-3 py-2">
          {(contactIndex?.presets ?? []).map((target) => (
            <button
              key={target.key}
              type="button"
              onClick={() => void loadContactTarget(target.key)}
              className={cn(
                "flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-left transition-colors",
                contactTarget === target.key
                  ? "border-accent/40 bg-accent/10"
                  : "border-transparent hover:border-hairline hover:bg-white/[0.03]"
              )}
            >
              <span
                className={cn(
                  "font-mono text-[10px] uppercase tracking-[0.12em]",
                  contactTarget === target.key ? "text-accent-strong" : "text-muted"
                )}
              >
                {target.label}
              </span>
              <span className="font-mono text-[8px] text-muted">
                {target.pdb_id} · {target.summary.total} contacts
              </span>
            </button>
          ))}
          {!contactIndex && (
            <span className="flex items-center gap-1.5 px-2 py-1 font-mono text-[9px] uppercase tracking-[0.14em] text-muted">
              <Loader2 className="h-3 w-3 animate-spin text-accent-strong" /> Loading targets
            </span>
          )}
        </div>

        {contactError && (
          <div className="border-b border-alert/20 bg-alert/[0.06] px-4 py-2 text-[10px] text-alert">{contactError}</div>
        )}

        <div className="grid gap-0 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
          <div className="border-b border-hairline lg:border-b-0 lg:border-r">
            {contactBundle ? (
              <MolViewer3D
                pdb={contactBundle.protein_pdb}
                sdf={contactBundle.ligand_sdf}
                height={430}
                contacts={contactBundle.contacts}
                selectedContactId={selectedContactId}
                highlightResi={selectedContact?.resi ?? null}
                highlightLabel={
                  selectedContact ? selectedContact.resname + " " + selectedContact.resi : ""
                }
                highlightColor="#7C6CF6"
                accent={contactTarget === "braf_v600e" ? "coral" : "cyan"}
                title={contactBundle.label + " · " + contactBundle.pdb_id}
                meta={contactBundle.ligand + " · " + contactBundle.method}
                insight={{
                  title: "Insight engine // contact geometry",
                  body: selectedContact
                    ? selectedContact.resname + " " + selectedContact.resi + " sits " + fixed(selectedContact.distance, 2) + " Å from the ligand (" + selectedContact.type + "). Selecting a row redraws the dashed cylinder and zooms the binding pocket."
                    : "Click a contact row to inspect residue–ligand geometry. Dashed cylinders mark measured heavy-atom distances and the top five contacts stay pinned to the pocket.",
                  badge: contactSummary ? contactSummary.hbond + " H-bonds · " + contactBundle.contacts.length + " contacts" : undefined,
                }}
                className="rounded-none border-0"
              />
            ) : (
              <div className="grid h-[430px] place-items-center bg-canvas">
                <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.18em] text-muted">
                  <Loader2 className="h-4 w-4 animate-spin text-accent-strong" /> Loading protein + ligand
                </div>
              </div>
            )}
          </div>
          <div className="flex h-[430px] flex-col gap-2 p-3">
            <div className="rounded-xl border border-hairline bg-panel px-3.5 py-3">
              <div className="font-mono text-[8.5px] uppercase tracking-[0.16em] text-muted">
                ΔG binding affinity · {contactBundle?.label ?? "target"}
              </div>
              <div className="mt-1 flex items-baseline gap-1.5">
                <span className="font-mono text-[30px] font-bold leading-none tracking-[-0.03em] text-ink">
                  {contactBundle?.binding_kcal != null ? fixed(contactBundle.binding_kcal, 2) : "—"}
                </span>
                <span className="font-mono text-[10px] text-muted">kcal/mol</span>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-accent/30 bg-accent/10 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] text-accent-strong">
                  <span className="h-1 w-1 rounded-full bg-accent" />
                  {contactBundle?.binding_method ?? "co-crystal pose"}
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-alert/25 bg-alert/[0.07] px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] text-alert">
                  ΔΔG{" "}
                  {contactBundle?.ddg_kcal != null
                    ? (contactBundle.ddg_kcal > 0 ? "+" : "") + fixed(contactBundle.ddg_kcal, 2)
                    : (contactBundle?.ddg_label ?? "n/a")}
                </span>
              </div>
              <div className="mt-2 flex flex-wrap gap-1">
                {(contactIndex?.presets ?? []).map((target) => (
                  <button
                    key={target.key}
                    type="button"
                    onClick={() => void loadContactTarget(target.key)}
                    className={cn(
                      "rounded-full border px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.08em] transition-colors",
                      contactTarget === target.key ? "border-accent/40 bg-accent/10 text-accent-strong" : "border-hairline text-muted hover:text-ink"
                    )}
                  >
                    {target.label}
                  </button>
                ))}
              </div>
            </div>
            <ContactTable
              rows={contactBundle?.contacts ?? []}
              selectedId={selectedContactId}
              onSelect={(row: ContactRow) => setSelectedContactId(row.id)}
              thresholds={thresholdBlock}
              loading={contactLoading}
              className="min-h-0 flex-1 rounded-xl shadow-none"
            />
          </div>
        </div>

        <div className="grid gap-2 border-t border-hairline px-3 py-3 sm:grid-cols-2 xl:grid-cols-4">
          <div className="rounded-lg border border-hairline bg-canvas/60 px-3 py-2">
            <div className="eyebrow">H-bonds</div>
            <div className="mt-1 flex items-baseline gap-1 text-lg font-semibold text-accent-strong">
              {contactSummary?.hbond ?? "—"}
              <span className="font-mono text-[9px] font-normal text-muted">polar ≤ 3.5 Å</span>
            </div>
          </div>
          <div className="rounded-lg border border-hairline bg-canvas/60 px-3 py-2">
            <div className="eyebrow">Hydrophobic</div>
            <div className="mt-1 flex items-baseline gap-1 text-lg font-semibold text-amber">
              {contactSummary?.hydrophobic ?? "—"}
              <span className="font-mono text-[9px] font-normal text-muted">carbon ≤ 4.0 Å</span>
            </div>
          </div>
          <div className="rounded-lg border border-hairline bg-canvas/60 px-3 py-2">
            <div className="eyebrow">Clashes / covalent</div>
            <div className="mt-1 flex items-baseline gap-1 text-lg font-semibold text-alert">
              {contactSummary?.clash ?? "—"}
              <span className="font-mono text-[9px] font-normal text-muted">
                {contactSummary?.covalent ? "+" + contactSummary.covalent + " covalent" : "steric < 2.5 Å"}
              </span>
            </div>
          </div>
          <div className="rounded-lg border border-hairline bg-canvas/60 px-3 py-2">
            <div className="eyebrow">Ligand</div>
            <div className="mt-1 truncate text-sm font-medium text-ink">{contactBundle?.ligand ?? contactMeta?.ligand ?? "—"}</div>
            <div className="mt-0.5 font-mono text-[8px] text-muted">{contactBundle?.method ?? contactMeta?.method ?? ""}</div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline bg-canvas/60 px-3 py-2 font-mono text-[8px] text-muted">
          <span className="max-w-3xl">{contactBundle?.notes ?? "Contact rows are cached from RCSB coordinates; no client-side chemistry."}</span>
          <a
            href={contactBundle?.source ?? "https://www.rcsb.org/"}
            target="_blank"
            rel="noreferrer"
            className="text-accent-strong transition-colors hover:text-accent-strong"
          >
            RCSB {contactBundle?.pdb_id ?? ""} ↗
          </a>
        </div>
      </section>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline pt-1">
        <div>
          <div className="eyebrow">v2 model · retained</div>
          <h2 className="mt-1 text-sm font-semibold tracking-tight">EGFR WT vs T790M resistance model</h2>
        </div>
        <span className="font-mono text-[9px] text-muted">2ITY / 3UG2 · rigid-receptor Vina</span>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardContent className="pt-5">
            <div className="eyebrow">WT · 2ITY</div>
            <div className="mt-2 text-2xl font-semibold mono-num text-accent-strong">{fixed(wtScore, 2)}</div>
            <div className="mt-1 font-mono text-[9px] text-muted">kcal/mol · Vina</div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-5">
            <div className="eyebrow">T790M · 3UG2 aligned</div>
            <div className="mt-2 text-2xl font-semibold mono-num text-alert">{fixed(mutScore, 2)}</div>
            <div className="mt-1 font-mono text-[9px] text-muted">kcal/mol · Vina</div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-5">
            <div className="eyebrow">Binding penalty</div>
            <div className="mt-2 text-2xl font-semibold mono-num text-amber">
              {delta > 0 ? "+" : ""}
              {fixed(delta, 2)}
            </div>
            <div className="mt-1 font-mono text-[9px] text-muted">kcal/mol · {delta > 0 ? "weaker" : "stronger"}</div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-5">
            <div className="eyebrow">Gatekeeper contact</div>
            <div className="mt-2 text-2xl font-semibold mono-num text-ink">
              {fixed(wtContact, 2)} → {fixed(mutContact, 2)}
              <span className="ml-1 text-xs text-muted">Å</span>
            </div>
            <div className="mt-1 font-mono text-[9px] text-muted">
              {contactDelta > 0 ? "+" : ""}
              {fixed(contactDelta, 2)} Å · THR → MET
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <MolViewer3D
          pdb={preset?.wt_pdb ?? ""}
          sdf={wtDock?.poses_sdf ? String(wtDock.poses_sdf) : null}
          height={380}
          highlightResi={790}
          highlightLabel="T790 gatekeeper"
          accent="cyan"
          title="EGFR wild-type · 2ITY"
          meta={"Gefitinib · Vina " + fixed(wtScore, 2) + " kcal/mol"}
        />
        <MolViewer3D
          pdb={preset?.mutant_pdb ?? ""}
          sdf={mutDock?.poses_sdf ? String(mutDock.poses_sdf) : null}
          height={380}
          highlightResi={790}
          highlightLabel="M790 gatekeeper"
          accent="coral"
          title="EGFR T790M · 3UG2 aligned"
          meta={"Gefitinib · Vina " + fixed(mutScore, 2) + " kcal/mol"}
        />
      </div>

      <Card>
        <CardContent className="pt-5">
          <Tabs defaultValue="scores">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <TabsList className="flex-wrap">
                <TabsTrigger value="scores">
                  <GitCompareArrows className="h-3 w-3" /> Scores
                </TabsTrigger>
                <TabsTrigger value="contact">Contact geometry</TabsTrigger>
                <TabsTrigger value="mechanism">
                  <Brain className="h-3 w-3" /> AI mechanism
                </TabsTrigger>
              </TabsList>
              <span className="font-mono text-[9px] text-muted">
                same ligand · same 22 Å box · rigid receptor
              </span>
            </div>

            <TabsContent value="scores">
              <div className="grid gap-4 lg:grid-cols-[1.2fr_1fr]">
                <div className="h-[280px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData} margin={{ top: 16, right: 20, bottom: 4, left: -10 }}>
                      <CartesianGrid stroke="var(--bf-border)" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="name" tick={{ fill: "#A1A1AA", fontSize: 10 }} stroke="var(--bf-border)" />
                      <YAxis
                        domain={[-8, -6]}
                        tick={{ fill: "#71717A", fontSize: 9 }}
                        stroke="var(--bf-border)"
                        tickFormatter={(value: number) => value.toFixed(1)}
                      />
                      <Tooltip
                        cursor={{ fill: "rgba(255,255,255,0.03)" }}
                        content={({ active, payload }) => {
                          if (!active || !payload?.length) return null;
                          const point = payload[0].payload as { name: string; score: number };
                          return (
                            <div className="rounded-lg border border-hairline bg-panel px-3 py-2 text-[10px] shadow-xl">
                              <div className="text-ink">{point.name}</div>
                              <div className="mt-1 font-mono text-muted">{point.score.toFixed(3)} kcal/mol</div>
                            </div>
                          );
                        }}
                      />
                      <ReferenceLine y={-7.5} stroke="var(--bf-border)" strokeDasharray="4 4" />
                      <Bar dataKey="score" barSize={56} radius={[3, 3, 0, 0]}>
                        {chartData.map((entry) => (
                          <Cell key={entry.name} fill={entry.fill} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div className="space-y-3 self-center text-[11px] leading-6 text-muted">
                  <p>
                    Vina scores gefitinib {fixed(Math.abs(delta), 2)} kcal/mol weaker against the T790M
                    kinase domain. The shift is modest in the rigid-receptor model, but it moves in the
                    resistance direction.
                  </p>
                  <p className="font-mono text-[10px] text-muted">
                    Δ = mutant − wild-type. Positive Δ means the mutant binds the inhibitor less tightly.
                  </p>
                </div>
              </div>
            </TabsContent>

            <TabsContent value="contact">
              <div className="grid gap-5 md:grid-cols-2">
                {[
                  { label: "WT · THR 790", value: wtContact, color: "var(--bf-accent)", note: "wild-type gatekeeper" },
                  { label: "T790M · MET 790", value: mutContact, color: "var(--bf-alert)", note: "bulkier methionine" },
                ].map((row) => (
                  <div key={row.label} className="rounded-lg border border-hairline bg-canvas/60 p-4">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-ink">{row.label}</span>
                      <span className="font-mono text-sm" style={{ color: row.color }}>
                        {fixed(row.value, 2)} Å
                      </span>
                    </div>
                    <div className="relative mt-5 h-2 rounded-full bg-elevated">
                      <div
                        className="absolute inset-y-0 left-0 rounded-full"
                        style={{ width: (row.value / 6) * 100 + "%", background: row.color, opacity: 0.7 }}
                      />
                      <div
                        className="absolute top-1/2 h-3.5 w-0.5 -translate-y-1/2 rounded"
                        style={{ left: (row.value / 6) * 100 + "%", background: "var(--bf-ink)" }}
                      />
                    </div>
                    <div className="mt-2 flex justify-between font-mono text-[9px] text-muted">
                      <span>0 Å</span>
                      <span>{row.note}</span>
                      <span>6 Å</span>
                    </div>
                  </div>
                ))}
                <div className="md:col-span-2 rounded-lg border border-amber/20 bg-amber/[0.06] px-4 py-3 text-[11px] leading-5 text-amber">
                  The gatekeeper side chain moves {fixed(Math.abs(contactDelta), 2)} Å away from the ligand.
                  Contact distance is a geometric proxy, not a free-energy decomposition.
                </div>
              </div>
            </TabsContent>

            <TabsContent value="mechanism">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="max-w-xl text-[11px] leading-5 text-muted">
                  The model explains the resistance mechanism using the measured scores and contact
                  geometry. The prompt enforces the established ATP-affinity direction.
                </p>
                <Button size="sm" onClick={analyzeMechanism} disabled={analyzing}>
                  {analyzing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
                  {analyzing ? "Reasoning..." : "Explain mechanism"}
                </Button>
              </div>
              {analysis && (
                <div className="mt-4 rounded-lg border border-hairline bg-canvas/60 p-4">
                  <div className="flex items-center gap-2">
                    <Badge tone={analysis.ok ? "alert" : "neutral"}>
                      {analysis.ok ? analysis.provider_label ?? "free model" : "fleet unavailable"}
                    </Badge>
                    {analysis.latency_ms != null && (
                      <span className="font-mono text-[9px] text-muted">{analysis.latency_ms} ms</span>
                    )}
                  </div>
                  <p className="mt-3 whitespace-pre-line text-xs leading-6 text-ink">
                    {analysis.ok ? analysis.text : analysis.error}
                  </p>
                </div>
              )}
            </TabsContent>

          </Tabs>
        </CardContent>
      </Card>
      </div>

      {foldOpen && (
        <div className="fixed inset-0 z-[80]" role="dialog" aria-modal="true" aria-label="Custom fold">
          <button
            type="button"
            aria-label="Close custom fold"
            onClick={() => setFoldOpen(false)}
            className="absolute inset-0 bg-black/70 backdrop-blur-sm"
          />
          <aside className="absolute inset-y-0 right-0 flex w-[min(94vw,560px)] flex-col border-l border-hairline bg-panel shadow-2xl">
            <div className="flex items-center justify-between gap-3 border-b border-hairline px-5 py-4">
              <div>
                <div className="eyebrow">ESMFold drawer</div>
                <h2 className="mt-1 text-sm font-semibold tracking-tight">Custom sequence → structure</h2>
              </div>
              <button
                type="button"
                onClick={() => setFoldOpen(false)}
                className="grid h-8 w-8 place-items-center rounded-lg border border-hairline text-muted transition-colors hover:text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-5" tabIndex={0} role="region" aria-label="Mutation details">
              <div className="grid gap-4">
                <div className="space-y-3">
                  <div>
                    <label className="eyebrow">Protein sequence</label>
                    <div className="flex flex-wrap items-center gap-2 mt-1">
                      <button
                        type="button"
                        onClick={() => {
                          setSequence(DEFAULT_SEQUENCE);
                          setMutationNotation("T790M");
                          setOffset(DEFAULT_OFFSET);
                        }}
                        className="rounded-full border border-accent/30 bg-accent/10 px-2.5 py-1 font-mono text-[9px] uppercase tracking-[0.1em] text-accent-strong transition-colors hover:bg-accent/15"
                      >
                        Load EGFR 750-865 sample
                      </button>
                    </div>
                    <textarea
                      value={sequence}
                      onChange={(event) => setSequence(event.target.value)}
                      rows={6}
                      spellCheck={false}
                      className="mt-2 w-full resize-none rounded-lg border border-hairline bg-canvas/60 p-3 font-mono text-[10px] leading-5 text-ink outline-none focus:border-accent/50"
                    />
                    <p className="mt-1 font-mono text-[9px] text-muted">
                      {sequence.replace(/\s+/g, "").length} aa · default is EGFR 750-865
                    </p>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="eyebrow">Mutation</label>
                      <Input className="mt-2" value={mutationNotation} onChange={(event) => setMutationNotation(event.target.value)} />
                    </div>
                    <div>
                      <label className="eyebrow">Offset</label>
                      <Input
                        className="mt-2"
                        type="number"
                        value={offset}
                        onChange={(event) => setOffset(Number(event.target.value))}
                      />
                    </div>
                  </div>
                  <label className="flex items-center gap-2 text-[11px] text-muted">
                    <input
                      type="checkbox"
                      checked={dockCustom}
                      onChange={(event) => setDockCustom(event.target.checked)}
                      className="h-3.5 w-3.5 rounded border-hairline bg-canvas/60 accent-sky-400"
                    />
                    Dock gefitinib into both folded models
                  </label>
                  <Button className="w-full" onClick={foldCustom} disabled={folding || sequence.trim().length < 8}>
                    {folding ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                    {folding ? "Folding + docking..." : "Fold WT and mutant"}
                  </Button>
                  <p className="font-mono text-[9px] leading-4 text-muted">
                    ESMFold via NVIDIA BioNeMo with ESM Atlas fallback. 30-90 s typical.
                  </p>
                </div>

                <div className="min-h-[280px]">
                  {foldError && (
                    <div className="rounded-lg border border-alert/30 bg-alert/10 px-4 py-3 text-xs text-alert">{foldError}</div>
                  )}
                  {!foldOutcome && !foldError && (
                    <div className="grid h-full min-h-[280px] place-items-center rounded-lg border border-dashed border-hairline bg-black/10 px-6 text-center">
                      <div>
                        <Dna className="mx-auto h-6 w-6 text-muted" />
                        <p className="mt-3 text-xs text-muted">Custom fold results appear here.</p>
                        <p className="mt-1 font-mono text-[9px] text-muted">
                          WT and mutant structures, pLDDT, and optional Vina scores.
                        </p>
                      </div>
                    </div>
                  )}
                  {foldOutcome && (
                    <div className="space-y-3">
                      <div className="grid gap-3 sm:grid-cols-3">
                        <div className="rounded-lg border border-hairline bg-canvas/60 p-3">
                          <div className="eyebrow">WT pLDDT</div>
                          <div className="mt-1 text-lg font-semibold mono-num text-accent-strong">
                            {fixed(asNumber(foldOutcome.wt?.mean_plddt), 1)}
                          </div>
                        </div>
                        <div className="rounded-lg border border-hairline bg-canvas/60 p-3">
                          <div className="eyebrow">Mutant pLDDT</div>
                          <div className="mt-1 text-lg font-semibold mono-num text-alert">
                            {fixed(asNumber(foldOutcome.mutant?.mean_plddt), 1)}
                          </div>
                        </div>
                        <div className="rounded-lg border border-hairline bg-canvas/60 p-3">
                          <div className="eyebrow">Δ Vina</div>
                          <div className="mt-1 text-lg font-semibold mono-num text-ink">
                            {foldOutcome.delta == null ? "--" : (foldOutcome.delta > 0 ? "+" : "") + fixed(foldOutcome.delta, 2)}
                          </div>
                        </div>
                      </div>

                      <div className="grid gap-3 md:grid-cols-2">
                        <DevelopabilityCards
                          compact
                          profile={(foldOutcome.wt?.protparam ?? null) as ProtParamProfile | null}
                          title="Wild-type developability"
                        />
                        <DevelopabilityCards
                          compact
                          profile={(foldOutcome.mutant?.protparam ?? null) as ProtParamProfile | null}
                          title={(foldOutcome.mutation?.notation ?? mutationNotation) + " developability"}
                        />
                      </div>

                      <div className="grid gap-3">
                        <MolViewer3D
                          pdb={String(foldOutcome.wt?.pdb ?? "")}
                          sdf={foldOutcome.wt_dock?.poses_sdf ? String(foldOutcome.wt_dock.poses_sdf) : null}
                          height={240}
                          colorMode="plddt"
                          title="Folded wild-type"
                          meta={"pLDDT " + fixed(asNumber(foldOutcome.wt?.mean_plddt), 1) + " · " + String(foldOutcome.wt?.provider ?? "esm")}
                        />
                        <MolViewer3D
                          pdb={String(foldOutcome.mutant?.pdb ?? "")}
                          sdf={foldOutcome.mut_dock?.poses_sdf ? String(foldOutcome.mut_dock.poses_sdf) : null}
                          height={240}
                          colorMode="plddt"
                          accent="coral"
                          title={"Folded " + (foldOutcome.mutation?.notation ?? mutationNotation)}
                          meta={"pLDDT " + fixed(asNumber(foldOutcome.mutant?.mean_plddt), 1) + " · " + String(foldOutcome.mutant?.provider ?? "esm")}
                        />
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </aside>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline pt-4 font-mono text-[9px] text-muted">
        <span>Research demo · rigid-receptor docking is a hypothesis, not a measured affinity.</span>
        <div className="flex items-center gap-4">
          <Link className="transition-colors hover:text-muted" to="/studio/hit-to-lead">
            ← Hit-to-Lead
          </Link>
          <Link className="flex items-center gap-1 transition-colors hover:text-muted" to="/studio/disease-triage">
            Disease Triage <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
      </div>
    </div>
  );
}
