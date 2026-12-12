import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  ArrowUpRight,
  Dna,
  FlaskConical,
  Github,
  HeartPulse,
  Pill,
  ScanLine,
  ShieldCheck,
} from "lucide-react";
import { GuidedTour } from "@/components/GuidedTour";
import { HeroHelix3D } from "@/components/HeroHelix3D";
import { api, type Health } from "@/lib/api";

const MODULES = [
  {
    code: "01",
    title: "Hit-to-Lead",
    href: "/studio/hit-to-lead",
    icon: FlaskConical,
    metric: "QED 0.81 · SA 2.4",
    copy: "Enumerate EGFR analogs, rescore R-groups server-side, and rank by QED, PAINS and hERG.",
  },
  {
    code: "02",
    title: "Disease Triage",
    href: "/studio/disease-triage",
    icon: HeartPulse,
    metric: "CVD 0.764 · DM 0.718",
    copy: "Six biomarkers, exact SHAP attribution, PubMed grounding, and a cited clinical synthesis.",
  },
  {
    code: "03",
    title: "Mutation 3D",
    href: "/studio/mutation-docking",
    icon: Dna,
    metric: "ΔG -7.78 kcal/mol",
    copy: "Compare WT EGFR with T790M in a specimen-first 3Dmol viewer and inspect contact shifts.",
  },
  {
    code: "04",
    title: "Drug Safety",
    href: "/studio/drug-safety",
    icon: Pill,
    metric: "FAERS · CPIC · CYP450",
    copy: "Live OpenFDA adverse-event telemetry, DDI matrix, pharmacogenomics and LLM briefings.",
  },
];

const BENCHMARKS = [
  { label: "Tox21 ROC-AUC", value: "0.818", note: "12-assay mean" },
  { label: "hERG ROC-AUC", value: "0.868", note: "LightGBM" },
  { label: "CVD ROC-AUC", value: "0.764", note: "synthetic cohort" },
  { label: "Diabetes ROC-AUC", value: "0.718", note: "synthetic cohort" },
  { label: "Gefitinib / 2ITY", value: "-7.78", note: "kcal/mol, Vina" },
  { label: "T790M shift", value: "+0.64", note: "kcal/mol, weaker" },
];

const PRESETS = [
  { label: "EGFR / Gefitinib", smiles: "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1", href: "/studio/hit-to-lead?name=Gefitinib" },
  { label: "BRAF V600E", smiles: "CN1CCN(CC1)c2ncnc3c2ncnc3C(F)(F)F", href: "/studio/mutation-docking?preset=braf_v600e" },
  { label: "Clopidogrel DDI", smiles: "COC(=O)C(Cc1ccccc1)SCc2ncccn2", href: "/studio/drug-safety?preset=clopidogrel-poly" },
];

const TICKER = [
  "SYSTEM STATUS: NOMINAL",
  "BIOFORGE AI NETWORK ACTIVE",
  "TOX21 AUC: 0.818",
  "hERG AUC: 0.868",
  "EGFR T790M ΔG: -9.4 kcal/mol",
  "RUN: #BF-9024",
  "© 2026 BIOFORGE AI LABS",
];

export function LandingPage() {
  const [health, setHealth] = useState<Health | null>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = "carbon";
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
    const url = `${href}${href.includes("?") ? "&" : "?"}smiles=${encodeURIComponent(smiles)}`;
    window.location.href = url;
  }

  return (
    <div data-theme="carbon" className="relative min-h-screen overflow-x-hidden bg-canvas pb-10 text-ink">
      <div className="pointer-events-none fixed inset-0 fui-grid opacity-50" />

      {/* viewport registration brackets */}
      <div className="pointer-events-none fixed inset-3 z-30 hidden md:block">
        <span className="absolute left-0 top-0 h-5 w-5 border-l border-t border-accent/40" />
        <span className="absolute right-0 top-0 h-5 w-5 border-r border-t border-accent/40" />
        <span className="absolute bottom-0 left-0 h-5 w-5 border-b border-l border-accent/40" />
        <span className="absolute bottom-0 right-0 h-5 w-5 border-b border-r border-accent/40" />
        <span className="absolute left-1/2 top-0 -translate-x-1/2 font-mono text-[11px] text-muted/60">+</span>
        <span className="absolute bottom-0 left-1/2 -translate-x-1/2 font-mono text-[11px] text-muted/60">+</span>
        <span className="absolute left-0 top-1/2 -translate-y-1/2 font-mono text-[11px] text-muted/60">+</span>
        <span className="absolute right-0 top-1/2 -translate-y-1/2 font-mono text-[11px] text-muted/60">+</span>
      </div>

      <header className="relative z-40">
        <div className="mx-auto flex h-[64px] max-w-[1480px] items-center gap-4 px-5 lg:px-10">
          <Link to="/" className="flex items-center gap-3">
            <span className="grid h-8 w-8 place-items-center">
              <Dna className="h-7 w-7 text-ink" strokeWidth={1.4} />
            </span>
            <span className="text-[15px] font-extrabold tracking-[0.02em]">BIOFORGE AI</span>
            <span className="hidden h-5 w-px bg-hairline sm:block" />
            <span className="hidden font-mono text-[10px] uppercase tracking-[0.22em] text-muted sm:block">
              Spatial clinical platform
            </span>
          </Link>

          <nav className="mx-auto hidden items-center gap-7 font-mono text-[10px] uppercase tracking-[0.2em] text-muted lg:flex">
            <a className="transition-colors hover:text-ink" href="#modules">Platform</a>
            <a className="transition-colors hover:text-ink" href="#benchmarks">Pipeline</a>
            <a className="transition-colors hover:text-ink" href="#benchmarks">Research</a>
            <a className="transition-colors hover:text-ink" href="#benchmarks">Datasets</a>
            <a className="transition-colors hover:text-ink" href="#footer">Documentation</a>
          </nav>

          <div className="ml-auto flex items-center gap-3 lg:ml-0">
            <span className="hidden items-center gap-2 font-mono text-[10px] uppercase tracking-[0.16em] text-muted md:flex">
              <span className="h-1.5 w-1.5 rounded-full bg-safe" />
              <span>{health ? health.free_models + " models" : "API offline"}</span>
            </span>
            <GuidedTour variant="landing" />
            <Link
              to="/studio/hit-to-lead"
              className="group inline-flex h-9 items-center gap-2 rounded-full bg-ink px-4 text-[12px] font-semibold text-canvas transition-transform hover:-translate-y-0.5"
            >
              Launch Studio
              <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            </Link>
          </div>
        </div>
      </header>

      <main className="relative z-10">
        <section className="relative mx-auto min-h-[calc(100svh-64px)] max-w-[1480px] px-5 pb-16 lg:px-10">
          <div className="pointer-events-none absolute inset-y-6 left-1/2 hidden w-[min(580px,52vw)] -translate-x-1/2 opacity-80 md:block">
            <HeroHelix3D className="h-full w-full" />
          </div>

          <div className="relative max-w-[540px] pt-8 md:pt-12">
            <h1 className="text-[48px] font-extrabold leading-[0.92] tracking-[-0.035em] md:text-[58px]">
              BIOFORGE <span className="text-accent">AI</span>
            </h1>
            <div className="mt-3 font-mono text-[10px] uppercase tracking-[0.28em] text-muted">
              De novo generative molecular platform
            </div>
            <p className="mt-6 max-w-[460px] text-[13px] leading-6 text-muted">
              Accelerating therapeutic discovery through deep neural biophysics, structural telemetry,
              and predictive chemical synthesis.
            </p>

            <div className="mt-8 flex w-full max-w-[480px] items-stretch border border-hairline bg-surface">
              <input
                type="text"
                placeholder="Enter target sequence or SMILES..."
                className="flex flex-1 bg-transparent px-4 py-3 font-mono text-[11px] text-ink placeholder:text-muted/60 focus:outline-none"
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    const target = e.currentTarget.value.trim();
                    if (target) {
                      handleQuickStart(target, "/studio/hit-to-lead");
                    }
                  }
                }}
              />
              <Link
                to="/studio/hit-to-lead"
                className="flex items-center gap-1.5 border-l border-hairline px-4 py-3 font-mono text-[10px] uppercase tracking-[0.1em] text-accent transition-colors hover:bg-accent/10"
              >
                Open in Studio
                <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[9px] uppercase tracking-[0.14em] text-muted">
              <span className="flex items-center gap-1.5">
                <span className="h-1.5 w-1.5 rounded-full bg-safe" />
                <span>{health ? health.free_models + " models" : "API offline"}</span>
              </span>
            </div>
          </div>

          {/* Quick-Start preset chips */}
          <div className="mt-8 flex flex-wrap gap-2">
            {PRESETS.map((p) => (
              <button
                key={p.label}
                type="button"
                onClick={() => handleQuickStart(p.smiles, p.href)}
                className="inline-flex items-center gap-1.5 rounded-full border border-hairline bg-surface px-3 py-1.5 text-[11px] font-medium transition-colors hover:border-accent/40 hover:text-accent"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-accent/70" />
                {p.label}
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            ))}
          </div>
        </section>

        <section id="modules" className="relative mx-auto max-w-[1480px] px-5 py-16 lg:px-10">
          <div className="flex flex-wrap items-end justify-between gap-4 border-t border-hairline pt-8">
            <div>
              <div className="eyebrow">Studio modules</div>
              <h2 className="mt-2 text-3xl font-semibold tracking-[-0.03em] md:text-4xl">Four labs. One engine.</h2>
            </div>
            <p className="max-w-md text-xs leading-6 text-muted">
              Every screen binds to the same live FastAPI science engine — RDKit, ESMFold, LightGBM,
              OpenFDA and PubMed.
            </p>
          </div>

          <div className="mt-8 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            {MODULES.map((module) => {
              const Icon = module.icon;
              return (
                <Link key={module.code} to={module.href} className="group relative overflow-hidden rounded-[16px] border border-hairline bg-panel p-5 transition-all hover:-translate-y-1 hover:border-accent/40">
                  <div className="flex items-center justify-between">
                    <span className="grid h-9 w-9 place-items-center rounded-lg border border-hairline bg-canvas text-accent">
                      <Icon className="h-4 w-4" />
                    </span>
                    <span className="font-mono text-[10px] tracking-[0.2em] text-muted">{module.code}</span>
                  </div>
                  <h3 className="mt-4 text-[15px] font-semibold">{module.title}</h3>
                  <p className="mt-2 min-h-[60px] text-[11.5px] leading-5 text-muted">{module.copy}</p>
                  <div className="mt-4 flex items-center justify-between border-t border-hairline pt-3">
                    <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-accent/90">{module.metric}</span>
                    <ArrowUpRight className="h-4 w-4 text-muted transition-colors group-hover:text-accent" />
                  </div>
                </Link>
              );
            })}
          </div>
        </section>

        <section id="benchmarks" className="relative border-y border-hairline bg-panel/40">
          <div className="mx-auto max-w-[1480px] px-5 py-14 lg:px-10">
            <div className="flex items-center gap-3">
              <ShieldCheck className="h-4 w-4 text-accent" />
              <span className="eyebrow">Verified benchmarks</span>
            </div>
            <h2 className="mt-2 text-2xl font-semibold tracking-[-0.02em] md:text-3xl">Measured, not implied.</h2>
            <div className="mt-8 grid gap-px overflow-hidden rounded-[14px] border border-hairline bg-hairline sm:grid-cols-2 lg:grid-cols-3">
              {BENCHMARKS.map((item) => (
                <div key={item.label} className="bg-canvas p-5">
                  <div className="font-mono text-[9px] uppercase tracking-[0.18em] text-muted">{item.label}</div>
                  <div className="mt-2 font-mono text-3xl font-semibold text-ink">{item.value}</div>
                  <div className="mt-1 text-[11px] text-muted">{item.note}</div>
                </div>
              ))}
            </div>
          </div>
        </section>

        <footer id="footer" className="relative mx-auto flex max-w-[1480px] flex-col gap-4 px-5 py-8 text-[11px] text-muted sm:flex-row sm:items-center sm:justify-between lg:px-10">
          <span className="font-mono uppercase tracking-[0.14em]">BioForge AI · research demo, not medical advice.</span>
          <div className="flex items-center gap-5">
            <a className="flex items-center gap-1.5 transition-colors hover:text-ink" href="https://github.com/shogun-support-99/bioforge-ai" target="_blank" rel="noreferrer">
              <Github className="h-3.5 w-3.5" /> Source
            </a>
            <Link className="flex items-center gap-1.5 transition-colors hover:text-ink" to="/studio/hit-to-lead">
              <ScanLine className="h-3.5 w-3.5" /> Studio
            </Link>
            <span className="flex items-center gap-1.5 font-mono">
              <span className="h-3 w-3 rounded-full" style={{ backgroundColor: health ? "var(--bf-teal)" : "var(--bf-alert)" }} />
              {health ? health.free_models + " models" : "API offline"}
            </span>
          </div>
        </footer>
      </main>

      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-hairline bg-canvas/85 backdrop-blur-md">
        <div className="flex h-7 items-center overflow-hidden">
          <div className="flex w-max items-center gap-8 whitespace-nowrap px-5 font-mono text-[9px] uppercase tracking-[0.18em] text-muted bf-marquee">
            {[0, 1].map((pass) => (
              <div key={pass} className="flex items-center gap-8">
                {TICKER.map((item) => (
                  <span key={pass + item} className="flex items-center gap-8">
                    {item}
                    <span className="text-accent/50">//</span>
                  </span>
                ))}
                <span className="flex items-center gap-8">
                  COMPUTE: {health ? health.cpu_pct.toFixed(0) : "14"}%
                  <span className="text-accent/50">//</span>
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
