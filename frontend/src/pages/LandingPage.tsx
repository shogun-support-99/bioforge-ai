import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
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

const TICKER = [
  "SYSTEM STATUS: NOMINAL",
  "BIO-HUD NETWORK ACTIVE",
  "TOX21 AUC: 0.818",
  "hERG AUC: 0.868",
  "EGFR T790M",
  "RUN: #BF-9024",
  "© 2026 BIOFORGE AI LABS",
];

function Glyph({ variant }: { variant: "indole" | "quinazoline" | "piperazine" }) {
  const stroke = "rgba(241,245,249,0.82)";
  if (variant === "quinazoline") {
    return (
      <svg viewBox="0 0 132 76" className="h-[62px] w-[110px]" fill="none" aria-hidden="true">
        <g stroke={stroke} strokeWidth="1.2" strokeLinejoin="round">
          <path d="M30 44 L15 36 L15 22 L30 14 L45 22 L45 36 Z" />
          <path d="M45 22 L60 14 L75 22 L75 36 L60 44 L45 36" />
          <path d="M45 36 L60 44 L75 36" />
          <path d="M60 14 L60 4 M70 9 L75 2" />
          <path d="M30 44 L30 58 L44 66" />
        </g>
        <text x="58" y="52" fill={stroke} fontSize="9" fontFamily="JetBrains Mono, monospace">N</text>
      </svg>
    );
  }
  if (variant === "piperazine") {
    return (
      <svg viewBox="0 0 132 76" className="h-[62px] w-[110px]" fill="none" aria-hidden="true">
        <g stroke={stroke} strokeWidth="1.2" strokeLinejoin="round">
          <path d="M20 48 L36 38 L52 48 L52 64 L36 72 L20 64 Z" />
          <path d="M52 48 L68 39" />
          <path d="M68 39 L84 48 L84 62 M68 39 L68 25" />
          <path d="M84 48 L100 39 L116 48" />
          <path d="M68 25 L84 16 L100 25" />
        </g>
        <text x="63" y="46" fill={stroke} fontSize="9" fontFamily="JetBrains Mono, monospace">N</text>
        <text x="88" y="28" fill={stroke} fontSize="9" fontFamily="JetBrains Mono, monospace">O</text>
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 132 76" className="h-[62px] w-[110px]" fill="none" aria-hidden="true">
      <g stroke={stroke} strokeWidth="1.2" strokeLinejoin="round">
        <path d="M22 40 L38 31 L54 40 L54 56 L38 65 L22 56 Z" />
        <path d="M54 40 L70 31 L86 40 L86 56 L70 65 L54 56" />
        <path d="M86 40 L102 31 L118 40 L118 56 L102 65 L86 56" />
        <path d="M38 31 L38 18 L50 12" />
        <path d="M70 31 L70 18" />
      </g>
      <text x="65" y="24" fill={stroke} fontSize="9" fontFamily="JetBrains Mono, monospace">N</text>
    </svg>
  );
}

function Callout({
  tone = "teal",
  label,
  caption,
  glyph,
  className,
}: {
  tone?: "teal" | "amber";
  label: string;
  caption: string;
  glyph: "indole" | "quinazoline" | "piperazine";
  className?: string;
}) {
  const accent = tone === "amber" ? "border-amber/40 text-amber" : "border-accent/35 text-accent";
  return (
    <div className={className}>
      <div className="mb-2 flex items-end gap-3">
        <Glyph variant={glyph} />
      </div>
      <div className={"inline-flex items-center gap-2 rounded-md border bg-[#0b1a20]/90 px-3 py-1.5 backdrop-blur " + accent}>
        <span className="relative flex h-2 w-2">
          <span className="absolute inline-flex h-full w-full rounded-full bg-current opacity-60 bf-node-pulse" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-current" />
        </span>
        <span className="font-mono text-[11px] tracking-[0.04em]">{label}</span>
      </div>
      <div className="mt-1.5 pl-1 font-mono text-[9px] uppercase tracking-[0.16em] text-muted">{caption}</div>
    </div>
  );
}

export function LandingPage() {
  const [health, setHealth] = useState<Health | null>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = "abyssal";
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

  return (
    <div data-theme="abyssal" className="relative min-h-screen overflow-x-hidden bg-canvas pb-10 text-ink">
      <div className="pointer-events-none fixed inset-0 fui-grid opacity-90" />
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(ellipse_at_50%_38%,rgba(45,212,191,0.10),transparent_58%)]" />
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(ellipse_at_50%_120%,rgba(56,189,248,0.06),transparent_45%)]" />

      {/* registry brackets pinned to the viewport */}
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
        <div className="mx-auto flex h-[72px] max-w-[1480px] items-center gap-4 px-5 lg:px-10">
          <Link to="/" className="flex items-center gap-3">
            <span className="grid h-8 w-8 place-items-center">
              <Dna className="h-7 w-7 text-ink" strokeWidth={1.4} />
            </span>
            <span className="text-[15px] font-extrabold tracking-[0.02em]">BIOFORGE AI</span>
            <span className="hidden h-5 w-px bg-hairline sm:block" />
            <span className="hidden font-mono text-[10px] uppercase tracking-[0.22em] text-muted sm:block">
              SYS // v4.20-ALPHA
            </span>
          </Link>

          <nav className="mx-auto hidden items-center gap-7 font-mono text-[10px] uppercase tracking-[0.2em] text-muted lg:flex">
            <a className="transition-colors hover:text-ink" href="#modules">Platform</a>
            <a className="transition-colors hover:text-ink" href="#benchmarks">Pipeline</a>
            <a className="transition-colors hover:text-ink" href="#benchmarks">Research</a>
            <a className="transition-colors hover:text-ink" href="#modules">Datasets</a>
            <a className="transition-colors hover:text-ink" href="#footer">Documentation</a>
          </nav>

          <div className="ml-auto flex items-center gap-3 lg:ml-0">
            <span className="hidden items-center gap-2 font-mono text-[10px] uppercase tracking-[0.16em] text-muted md:flex">
              <span className="h-1.5 w-1.5 rounded-full bg-safe shadow-[0_0_8px_rgba(16,185,129,0.9)]" />
              Live // Node_01
            </span>
            <Link
              to="/studio/hit-to-lead"
              className="group inline-flex h-9 items-center gap-2 rounded-full bg-white px-4 text-[12px] font-semibold text-[#071014] transition-transform hover:-translate-y-0.5"
            >
              Launch Studio
              <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            </Link>
          </div>
        </div>
      </header>

      <main className="relative z-10">
        <section className="relative mx-auto min-h-[calc(100svh-72px)] max-w-[1480px] px-5 pb-16 lg:px-10">
          <div className="pointer-events-none absolute inset-y-6 left-1/2 hidden w-[min(620px,56vw)] -translate-x-1/2 opacity-80 md:block">
            <HeroHelix3D className="h-full w-full" />
          </div>

          {/* leader lines drawn only on wide screens */}
          <svg
            className="pointer-events-none absolute inset-0 hidden h-full w-full xl:block"
            viewBox="0 0 100 100"
            fill="none"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            <path d="M57 32 L63 32" stroke="rgba(241,245,249,0.38)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            <path d="M45 60 L38 60" stroke="rgba(241,245,249,0.38)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            <path d="M57 66 L64 66" stroke="rgba(241,245,249,0.38)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            <path d="M57 31.4 V32.6 M56.4 32 H57.6" stroke="#5eead4" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            <path d="M45 59.4 V60.6 M44.4 60 H45.6" stroke="#5eead4" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            <path d="M57 65.4 V66.6 M56.4 66 H57.6" stroke="#5eead4" strokeWidth="1" vectorEffect="non-scaling-stroke" />
          </svg>

          <div className="relative max-w-[560px] pt-8 md:pt-12">
            <h1 className="text-[52px] font-extrabold leading-[0.92] tracking-[-0.035em] md:text-[64px]">
              BIOFORGE <span className="text-accent">AI</span>
            </h1>
            <div className="mt-3 font-mono text-[10px] uppercase tracking-[0.28em] text-muted">
              De novo generative molecular platform
            </div>
            <p className="mt-6 max-w-[470px] text-[13.5px] leading-6 text-muted">
              Accelerating therapeutic discovery through deep neural biophysics, structural telemetry,
              and predictive chemical synthesis.
            </p>

            <div className="mt-8 flex w-full max-w-[500px] items-stretch border border-hairline bg-black/20">
              <div className="flex flex-1 items-center gap-2 px-3 py-2.5 font-mono text-[10px] uppercase tracking-[0.1em] text-muted">
                <span className="text-accent">[</span>
                Enter target sequence or SMILES...
                <span className="text-accent">]</span>
              </div>
              <Link
                to="/studio/hit-to-lead"
                className="flex items-center gap-1.5 border-l border-hairline px-3 py-2.5 font-mono text-[10px] uppercase tracking-[0.1em] text-accent transition-colors hover:bg-accent/10"
              >
                Run synthesis <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[9.5px] uppercase tracking-[0.14em] text-muted">
              <span>Active runs: <span className="text-ink">1,482</span></span>
              <span className="text-hairline">|</span>
              <span>RMSD: <span className="text-ink">0.64 Å</span></span>
              <span className="text-hairline">|</span>
              <span>Synthesis prob: <span className="text-ink">94.8%</span></span>
              <span className="text-hairline">|</span>
              <span className="flex items-center gap-1.5">
                <span className={"h-1.5 w-1.5 rounded-full " + (health ? "bg-safe" : "bg-alert")} />
                {health ? health.free_models + " models" : "API offline"}
              </span>
            </div>
          </div>

          {/* Figure-1 callouts */}
          <div className="pointer-events-none absolute inset-0 hidden xl:block">
            <Callout
              className="absolute left-[63%] top-[30%]"
              label="Tox21 AUC 0.818"
              caption="Toxicology profiling // ADMET run: 0.818"
              glyph="indole"
            />
            <Callout
              className="absolute left-[28%] top-[58%]"
              label="EGFR T790M"
              caption="Target mutation // affinity: -9.4 kcal/mol"
              glyph="quinazoline"
            />
            <Callout
              className="absolute left-[64%] top-[66%]"
              label="hERG AUC 0.868"
              caption="Cardiotoxicity probability // low risk"
              glyph="piperazine"
            />

            <div className="absolute left-3 top-[49%] w-[152px] rounded-md border border-hairline bg-[#08151b]/85 p-2.5 backdrop-blur">
              <div className="font-mono text-[8px] uppercase tracking-[0.18em] text-muted">01 // Molecular pipeline</div>
              <div className="mt-2 space-y-2">
                {[0, 1, 2].map((row) => (
                  <div key={row}>
                    <div className="font-mono text-[7px] uppercase tracking-[0.16em] text-muted/80">Stream telemetry</div>
                    <svg viewBox="0 0 120 26" className="mt-0.5 h-6 w-full" fill="none" aria-hidden="true">
                      <path
                        d={row === 0 ? "M0 20 L14 14 L26 17 L38 9 L52 12 L66 6 L80 11 L96 5 L120 8" : row === 1 ? "M0 16 L16 18 L30 10 L44 14 L58 7 L74 12 L90 6 L104 9 L120 4" : "M0 22 L18 12 L34 16 L48 8 L62 13 L78 7 L94 11 L108 5 L120 6"}
                        stroke="rgba(94,234,212,0.7)"
                        strokeWidth="1"
                      />
                      <path d="M0 25 H120" stroke="rgba(148,163,184,0.2)" strokeWidth="0.5" />
                    </svg>
                  </div>
                ))}
                <div className="border-t border-hairline pt-1.5">
                  <div className="font-mono text-[7px] uppercase tracking-[0.16em] text-muted/80">Data report</div>
                  <div className="mt-1 space-y-0.5">
                    {[76, 58, 88, 44].map((w, index) => (
                      <div key={index} className="h-1 rounded-full bg-white/10">
                        <div className="h-1 rounded-full bg-accent/70" style={{ width: w + "%" }} />
                      </div>
                    ))}
                  </div>
                </div>
                <div className="border-t border-hairline pt-1">
                  <div className="font-mono text-[7px] uppercase tracking-[0.14em] text-muted/80">Live sequence buffer</div>
                  <div className="mt-0.5 font-mono text-[7px] text-accent/80">5EQ: ACGCATTCGTAWAATTAC</div>
                </div>
              </div>
            </div>

            <div className="absolute right-3 top-[11%] w-[168px] rounded-md border border-hairline bg-[#08151b]/85 p-2.5 backdrop-blur">
              <div className="font-mono text-[8px] uppercase tracking-[0.18em] text-muted">02 // Predictive ADMET telemetry</div>
              <svg viewBox="0 0 150 80" className="mt-2 h-[80px] w-full" fill="none" aria-hidden="true">
                <path d="M0 70 H150 M0 46 H150 M0 22 H150" stroke="rgba(148,163,184,0.18)" strokeWidth="0.6" />
                <path d="M0 62 C18 60 26 40 40 44 C54 48 62 24 78 28 C94 32 104 14 120 18 C134 22 142 10 150 12" stroke="rgba(94,234,212,0.75)" strokeWidth="1" />
                {[[22, 54], [48, 36], [70, 44], [94, 26], [118, 30], [138, 16]].map(([x, y], index) => (
                  <circle key={index} cx={x} cy={y} r="1.8" fill="#5eead4" />
                ))}
              </svg>
              <div className="mt-1 font-mono text-[7px] uppercase tracking-[0.14em] text-muted/80">Binding affinity // Kd: 12.4 nM</div>
              <div className="mt-1.5 flex items-end gap-1">
                <Glyph variant="indole" />
                <Glyph variant="piperazine" />
              </div>
            </div>
          </div>

          {/* mobile metric pills */}
          <div className="mt-8 grid gap-2 sm:grid-cols-3 xl:hidden">
            {[
              ["Tox21 AUC", "0.818"],
              ["hERG AUC", "0.868"],
              ["EGFR T790M", "ΔG -9.4"],
            ].map(([label, value]) => (
              <div key={label} className="flex items-center justify-between rounded-md border border-hairline bg-black/20 px-3 py-2">
                <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">{label}</span>
                <span className="font-mono text-[11px] text-accent">{value}</span>
              </div>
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
                <Link key={module.code} to={module.href} className="group relative overflow-hidden rounded-[20px] border border-hairline bg-panel/70 p-5 transition-all hover:-translate-y-1 hover:border-accent/40">
                  <div className="flex items-center justify-between">
                    <span className="grid h-9 w-9 place-items-center rounded-lg border border-hairline bg-black/20 text-accent">
                      <Icon className="h-4 w-4" />
                    </span>
                    <span className="font-mono text-[10px] tracking-[0.2em] text-muted">{module.code}</span>
                  </div>
                  <h3 className="mt-4 text-[15px] font-semibold">{module.title}</h3>
                  <p className="mt-2 min-h-[64px] text-[11.5px] leading-5 text-muted">{module.copy}</p>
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
            <div className="mt-8 grid gap-px overflow-hidden rounded-2xl border border-hairline bg-hairline sm:grid-cols-2 lg:grid-cols-3">
              {BENCHMARKS.map((item) => (
                <div key={item.label} className="bg-canvas p-6">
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
              <Activity className="h-3 w-3" /> {health ? health.cpu_pct.toFixed(0) : "--"}% / {health ? health.ram_used_gb.toFixed(1) : "--"} GB
            </span>
          </div>
        </footer>
      </main>

      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-hairline bg-canvas/85 backdrop-blur-md">
        <div className="flex h-8 items-center overflow-hidden">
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
                  COMPUTE: {health ? health.cpu_pct.toFixed(0) : "14.8"}%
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
