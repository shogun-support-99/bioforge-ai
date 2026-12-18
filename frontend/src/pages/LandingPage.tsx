import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  Dna,
  FlaskConical,
  Github,
  HeartPulse,
  Pill,
  ScanLine,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { GuidedTour } from "@/components/GuidedTour";
import { DiscoveryStories } from "@/components/DiscoveryStories";
import { HeroMolecule } from "@/components/HeroMolecule";
import { CountUp } from "@/components/CountUp";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/ThemeToggle";
import { useTheme } from "@/context/ThemeContext";
import { api, type Health } from "@/lib/api";
import { cn } from "@/lib/utils";

const MODULES = [
  {
    code: "01",
    title: "Hit-to-Lead",
    href: "/studio/hit-to-lead?name=Gefitinib",
    icon: FlaskConical,
    span: "lg:col-span-7",
    metric: "Tox21 ROC-AUC 0.818",
    metricNote: "hERG ROC-AUC 0.868",
    copy: "Edit a scaffold, rescore analogs server-side, and rank candidates by QED, PAINS and hERG liability.",
    cta: "Open screening workbench",
  },
  {
    code: "02",
    title: "Disease Triage",
    href: "/studio/disease-triage?preset=high",
    icon: HeartPulse,
    span: "lg:col-span-5",
    metric: "Exact SHAP attribution",
    metricNote: "CVD ROC-AUC 0.764",
    copy: "Six biomarkers, cited PubMed grounding, and a baseline simulator with exact risk deltas.",
    cta: "Run a triage",
  },
  {
    code: "03",
    title: "Mutation & RFD4-Proteina",
    href: "/studio/mutation-docking?preset=1",
    icon: Dna,
    span: "lg:col-span-5",
    metric: "EGFR T790M Δ +0.64 kcal/mol",
    metricNote: "2ITY / 3UG2 aligned",
    copy: "Inspect WT and T790M contact geometry in 3D, then profile a de novo RFD4 design.",
    cta: "Open structure viewer",
  },
  {
    code: "04",
    title: "Drug Safety",
    href: "/studio/drug-safety?preset=clopidogrel-poly",
    icon: Pill,
    span: "lg:col-span-7",
    metric: "Live OpenFDA FAERS",
    metricNote: "CPIC · CYP450 · DDI",
    copy: "Trace real adverse-event signals, pharmacogenomic alerts, and CYP450 cross-inhibition for a regimen.",
    cta: "Inspect a safety case",
  },
];

const PRESETS = [
  {
    label: "EGFR / Gefitinib",
    smiles: "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1",
    href: "/studio/hit-to-lead?name=Gefitinib",
  },
  { label: "BRAF V600E", smiles: "CN1CCN(CC1)c2ncnc3c2ncnc3C(F)(F)F", href: "/studio/mutation-docking?preset=braf_v600e" },
  { label: "Clopidogrel DDI", smiles: "COC(=O)C(Cc1ccccc1)SCc2ncccn2", href: "/studio/drug-safety?preset=clopidogrel-poly" },
];


const TARGET_ROUTES: Record<string, { target: string; smiles?: string; name?: string }> = {
  egfr: { target: "EGFR" },
  braf: { target: "BRAF", smiles: "CC1=CC(=CC(=C1)C2=NC(=NC(=O)N2C3CC3)C(F)(F)F)OCCOC", name: "Vemurafenib" },
  "braf v600e": { target: "BRAF", smiles: "CC1=CC(=CC(=C1)C2=NC(=NC(=O)N2C3CC3)C(F)(F)F)OCCOC", name: "Vemurafenib" },
  mpro: { target: "Mpro", smiles: "CC(C)C1=NC(=NC(=O)N1C(C)C)C(C)C", name: "Nirmatrelvir" },
  "sars-cov-2 mpro": { target: "Mpro", smiles: "CC(C)C1=NC(=NC(=O)N1C(C)C)C(C)C", name: "Nirmatrelvir" },
};

const DATASETS: { name: string; detail: string; value: string; numeric?: number; decimals?: number }[] = [
  { name: "Tox21", detail: "12-assay toxicity ensemble", value: "ROC-AUC 0.818", numeric: 0.818, decimals: 3 },
  { name: "hERG", detail: "Cardiotoxicity classifier", value: "ROC-AUC 0.868", numeric: 0.868, decimals: 3 },
  { name: "OpenFDA", detail: "FAERS + label evidence", value: "Live query" },
  { name: "RCSB PDB", detail: "2ITY / 3UG2 structures", value: "Aligned" },
];

export function LandingPage() {
  const navigate = useNavigate();
  const [health, setHealth] = useState<Health | null>(null);
  const { theme, toggleTheme } = useTheme();
  const [query, setQuery] = useState("");

  useEffect(() => {
    let alive = true;
    api
      .health()
      .then((value) => {
        if (alive) setHealth(value);
      })
      .catch(() => {
        if (alive) setHealth(null);
      });
    return () => {
      alive = false;
    };
  }, []);

  function handleQuickStart(smiles: string, href: string) {
    const url = href + (href.includes("?") ? "&" : "?") + "smiles=" + encodeURIComponent(smiles);
    window.location.href = url;
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = query.trim();
    if (!value) return;
    const targetRoute = TARGET_ROUTES[value.toLowerCase().replace(/\s+/g, " ")];
    if (targetRoute) {
      const params = new URLSearchParams({ target: targetRoute.target });
      if (targetRoute.smiles) params.set("smiles", targetRoute.smiles);
      if (targetRoute.name) params.set("name", targetRoute.name);
      navigate("/studio/hit-to-lead?" + params.toString());
      return;
    }
    navigate("/studio/hit-to-lead?smiles=" + encodeURIComponent(value));
  }

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <header className="sticky top-0 z-40 border-b border-hairline bg-canvas/90 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-[1280px] items-center gap-3 px-4 sm:gap-6 sm:px-5 lg:px-8">
          <Link to="/" className="flex shrink-0 items-center gap-2.5" aria-label="BioForge AI home">
            <span className="grid h-8 w-8 place-items-center rounded-lg border border-hairline bg-panel">
              <Dna className="h-[18px] w-[18px] text-ink" strokeWidth={1.5} />
            </span>
            <span className="hidden text-[13px] font-bold tracking-[0.08em] min-[420px]:inline">BIOFORGE AI</span>
          </Link>

          <nav className="ml-2 hidden items-center gap-1 lg:flex" aria-label="Main">
            {[
              ["Platform", "#platform"],
              ["Modules", "#modules"],
              ["Methods", "#methods"],
            ].map(([label, href]) => (
              <a
                key={label}
                href={href}
                className="rounded-md px-3 py-2 text-xs font-medium text-muted transition-colors hover:bg-elevated hover:text-ink"
              >
                {label}
              </a>
            ))}
            <a
              href="https://github.com/shogun-support-99/bioforge-ai"
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1.5 rounded-md px-3 py-2 text-xs font-medium text-muted transition-colors hover:bg-elevated hover:text-ink"
            >
              GitHub <ArrowUpRight className="h-3 w-3" />
            </a>
          </nav>

          <div className="ml-auto flex items-center gap-2">
            <ThemeToggle theme={theme} onToggle={toggleTheme} />
            <Button asChild size="sm" className="h-9 px-4">
              <Link to="/studio/hit-to-lead">
                <span className="hidden sm:inline">Launch Studio</span><span className="sm:hidden">Studio</span> <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </div>
        </div>
      </header>

      <main>
        <section id="platform" className="mx-auto max-w-[1280px] px-5 pb-16 pt-12 lg:px-8 lg:pb-24 lg:pt-20">
          <div className="grid items-start gap-10 lg:grid-cols-12 lg:gap-10">
            <div className="lg:col-span-7">
              <div className="bf-reveal flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted">
                <span className={cn("h-1.5 w-1.5 rounded-full", health ? "bg-safe" : "bg-amber")} />
                Computational discovery workstation
              </div>
              <h1 style={{ "--bf-delay": "70ms" } as React.CSSProperties} className="bf-reveal mt-5 max-w-[720px] text-[clamp(2.85rem,5.1vw,4.6rem)] leading-[0.96] tracking-[-0.035em]">
                From molecule to evidence,
                <span className="display-serif mt-1 block italic text-ink">in one workspace.</span>
              </h1>
              <p style={{ "--bf-delay": "140ms" } as React.CSSProperties} className="bf-reveal mt-6 max-w-[560px] text-sm leading-7 text-muted">
                Screen leads, explain risk, inspect resistance mutations, and check pharmacovigilance
                against one connected science engine. Every result names its source.
              </p>

              <form
                onSubmit={handleSubmit}
                style={{ "--bf-delay": "210ms" } as React.CSSProperties}
                className="bf-search-shell bf-reveal mt-8 flex max-w-[580px] items-center gap-2 rounded-xl border border-hairline bg-panel p-1.5 shadow-panel"
              >
                <ScanLine className="ml-2 h-4 w-4 shrink-0 text-muted" strokeWidth={1.5} />
                <input
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  aria-label="SMILES or target"
                  placeholder="Enter a SMILES string or target"
                  className="h-9 min-w-0 flex-1 bg-transparent px-1 text-sm text-ink placeholder:text-muted focus:outline-none"
                />
                <Button type="submit" size="sm" className="h-9 px-4" disabled={!query.trim()}>
                  Analyze <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </form>

              <div style={{ "--bf-delay": "280ms" } as React.CSSProperties} className="bf-reveal mt-5 flex flex-wrap items-center gap-2">
                <span className="mr-1 text-[11px] font-medium text-muted">Reference cases</span>
                {PRESETS.map((preset) => (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => handleQuickStart(preset.smiles, preset.href)}
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-hairline bg-panel px-2.5 text-[11px] font-medium text-muted transition-colors hover:border-accent/40 hover:text-ink"
                  >
                    {preset.label}
                    <ArrowUpRight className="h-3 w-3" />
                  </button>
                ))}
              </div>

            </div>

            <div className="lg:col-span-5 lg:row-span-2">
              <div className="bf-reveal" style={{ "--bf-delay": "130ms" } as React.CSSProperties}>
                <HeroMolecule />
              </div>
              <div className="bf-reveal mt-4 overflow-hidden rounded-xl border border-hairline bg-panel shadow-panel" style={{ "--bf-delay": "220ms" } as React.CSSProperties}>
                <div className="flex items-center justify-between border-b border-hairline px-5 py-4">
                  <div>
                    <div className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted">Reference inspection</div>
                    <div className="mt-1 text-sm font-semibold">Gefitinib · EGFR</div>
                  </div>
                  <Badge tone="accent">Approved drug</Badge>
                </div>

                <div className="border-b border-hairline px-5 py-4">
                  <div className="text-[10px] font-medium uppercase tracking-[0.1em] text-muted">Canonical SMILES</div>
                  <div
                    className="mt-2 truncate font-mono text-[11px] text-ink"
                    title="COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1"
                  >
                    COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-px bg-hairline">
                  {[
                    { label: "QED", value: 0.518, decimals: 3 },
                    { label: "Synthetic accessibility", value: 2.4, decimals: 1 },
                    { label: "Tox21 ROC-AUC", value: 0.818, decimals: 3 },
                    { label: "hERG ROC-AUC", value: 0.868, decimals: 3 },
                  ].map((metric) => (
                    <div key={metric.label} className="bg-panel px-5 py-4">
                      <div className="text-[10px] font-medium text-muted">{metric.label}</div>
                      <CountUp value={metric.value} decimals={metric.decimals} className="mono-num mt-1 block text-xl font-semibold text-ink" />
                    </div>
                  ))}
                </div>

                <div className="flex items-center justify-between gap-3 border-t border-hairline px-5 py-4">
                  <div className="min-w-0">
                    <div className="text-[10px] font-medium uppercase tracking-[0.1em] text-muted">Closest FDA match</div>
                    <div className="mt-1 flex items-center gap-2">
                      <span className="text-xs font-semibold">Gefitinib</span>
                      <span className="mono-num rounded border border-safe/30 bg-safe/10 px-1.5 py-0.5 text-[10px] font-semibold text-safe">
                        1.00
                      </span>
                    </div>
                  </div>
                  <Link
                    to="/studio/hit-to-lead?name=Gefitinib"
                    className="inline-flex shrink-0 items-center gap-1 text-[11px] font-semibold text-accent-strong hover:underline"
                  >
                    Inspect <ArrowUpRight className="h-3 w-3" />
                  </Link>
                </div>
              </div>
              <p className="mt-3 flex items-center gap-1.5 text-[10px] leading-4 text-muted">
                <Check className="h-3 w-3 text-safe" /> Computed from the bundled seed ligand and verified FDA reference library.
              </p>
            </div>

            <div className="bf-reveal mt-1 flex flex-wrap items-center gap-3 lg:col-span-7" style={{ "--bf-delay": "320ms" } as React.CSSProperties}>
              <GuidedTour variant="landing" />
              <span className="flex items-center gap-1.5 text-[11px] text-muted">
                <ShieldCheck className="h-3.5 w-3.5 text-safe" />
                {health ? "Science API online" : "Science API unavailable"}
              </span>
            </div>
          </div>
        </section>

        <DiscoveryStories />

        <section id="modules" className="border-y border-hairline bg-elevated/35">
          <div className="mx-auto max-w-[1280px] px-5 py-16 lg:px-8 lg:py-20">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">Product showcase</div>
                <h2 className="mt-2 text-3xl font-semibold tracking-[-0.03em] md:text-4xl">Four modules. One pipeline.</h2>
              </div>
              <p className="max-w-[430px] text-xs leading-6 text-muted">
                Each workspace shares the same science engine, candidate context, and export layer.
                No disconnected demos.
              </p>
            </div>

            <div className="mt-9 grid gap-4 lg:grid-cols-12">
              {MODULES.map((module, index) => {
                const Icon = module.icon;
                return (
                  <Link
                    key={module.code}
                    to={module.href}
                    className={cn(
                      "bf-reveal group flex min-h-[230px] flex-col rounded-xl border border-hairline bg-panel p-6 transition-colors hover:border-accent/40",
                      module.span
                    )}
                    style={{ "--bf-delay": (index * 80) + "ms" } as React.CSSProperties}
                  >
                    <div className="flex items-center justify-between">
                      <span className="grid h-9 w-9 place-items-center rounded-lg border border-hairline bg-elevated text-ink">
                        <Icon className="h-[18px] w-[18px]" strokeWidth={1.5} />
                      </span>
                      <span className="mono-num text-[10px] text-muted">{module.code}</span>
                    </div>
                    <h3 className="mt-5 text-lg font-semibold tracking-tight">{module.title}</h3>
                    <p className="mt-2 max-w-[480px] text-xs leading-6 text-muted">{module.copy}</p>
                    <div className="mt-auto flex flex-wrap items-end justify-between gap-3 pt-6">
                      <div>
                        <div className="mono-num text-sm font-semibold text-ink">{module.metric}</div>
                        <div className="mt-0.5 text-[10px] text-muted">{module.metricNote}</div>
                      </div>
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-muted transition-colors group-hover:text-accent-strong">
                        {module.cta} <ArrowUpRight className="h-3.5 w-3.5" />
                      </span>
                    </div>
                  </Link>
                );
              })}
            </div>
          </div>
        </section>

        <section id="methods" className="mx-auto max-w-[1280px] px-5 py-16 lg:px-8">
          <div className="grid gap-10 lg:grid-cols-12">
            <div className="lg:col-span-4">
              <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">
                <ShieldCheck className="h-3.5 w-3.5 text-accent-strong" /> Methods & provenance
              </div>
              <h2 className="mt-3 text-2xl font-semibold tracking-[-0.03em]">Measured, not implied.</h2>
              <p className="mt-3 max-w-sm text-xs leading-6 text-muted">
                Model metrics, datasets, and live-versus-cached provenance are exposed in the product.
                Computational hypotheses are never presented as assay results.
              </p>
            </div>
            <div className="lg:col-span-8">
              <div className="divide-y divide-hairline rounded-xl border border-hairline bg-panel">
                {DATASETS.map((dataset) => (
                  <div key={dataset.name} className="grid gap-2 px-5 py-4 sm:grid-cols-[160px_1fr_auto] sm:items-center">
                    <div className="text-xs font-semibold">{dataset.name}</div>
                    <div className="text-xs text-muted">{dataset.detail}</div>
                    <div className="mono-num text-xs font-semibold text-ink">
                      {dataset.numeric == null ? dataset.value : <CountUp value={dataset.numeric} decimals={dataset.decimals} prefix="ROC-AUC " />}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-hairline">
        <div className="mx-auto grid max-w-[1280px] gap-8 px-5 py-10 sm:grid-cols-2 lg:grid-cols-4 lg:px-8">
          <div className="sm:col-span-2">
            <Link to="/" aria-label="BioForge AI home" className="flex items-center gap-2.5">
              <span className="grid h-8 w-8 place-items-center rounded-lg border border-hairline bg-panel">
                <Dna className="h-[18px] w-[18px]" strokeWidth={1.5} />
              </span>
              <span className="hidden text-[13px] font-bold tracking-[0.08em] min-[420px]:inline">BIOFORGE AI</span>
            </Link>
            <p className="mt-3 max-w-sm text-xs leading-6 text-muted">
              A computational discovery workstation for medicinal chemistry, clinical triage, structural
              biology, and pharmacovigilance.
            </p>
          </div>
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted">Product</div>
            <div className="mt-3 flex flex-col gap-2 text-xs">
              <Link to="/studio/hit-to-lead" className="hover:text-accent-strong">Hit-to-Lead</Link>
              <Link to="/studio/disease-triage" className="hover:text-accent-strong">Disease Triage</Link>
              <Link to="/studio/mutation-docking" className="hover:text-accent-strong">Mutation 3D</Link>
              <Link to="/studio/drug-safety" className="hover:text-accent-strong">Drug Safety</Link>
            </div>
          </div>
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted">Project</div>
            <div className="mt-3 flex flex-col gap-2 text-xs">
              <a href="https://github.com/shogun-support-99/bioforge-ai" target="_blank" rel="noreferrer" className="flex items-center gap-1.5 hover:text-accent-strong">
                <Github className="h-3.5 w-3.5" /> Source on GitHub
              </a>
              <a href="#methods" className="hover:text-accent-strong">Methods & validation</a>
              <Link to="/studio/hit-to-lead" className="flex items-center gap-1.5 hover:text-accent-strong">
                <Sparkles className="h-3.5 w-3.5" /> Open the studio
              </Link>
            </div>
          </div>
        </div>
        <div className="border-t border-hairline">
          <div className="mx-auto flex max-w-[1280px] flex-col gap-2 px-5 py-4 text-[10px] text-muted sm:flex-row sm:items-center sm:justify-between lg:px-8">
            <span>© 2026 BioForge AI. Research and educational use only.</span>
            <span>Not medical advice. Docking and ADMET values are computational hypotheses.</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
