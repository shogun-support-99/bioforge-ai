import { Link } from "react-router-dom";
import {
  ArrowRight,
  ArrowUpRight,
  Dna,
  FlaskConical,
  Github,
  HeartPulse,
  Sparkles,
} from "lucide-react";
import { HeroHelix3D } from "@/components/HeroHelix3D";
import { Badge } from "@/components/ui/badge";
import { BorderBeam } from "@/components/ui/border-beam";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { NumberTicker } from "@/components/ui/number-ticker";

const MODULES = [
  {
    code: "01",
    title: "Hit-to-Lead Lab",
    description: "Enumerate EGFR analogs, rank by QED and Tox21/hERG, then dock the winner into the 2ITY ATP pocket.",
    icon: FlaskConical,
    href: "/studio/hit-to-lead",
    metric: "15 analogs · seed Vina -7.78",
    tone: "text-accent",
  },
  {
    code: "02",
    title: "Disease Triage",
    description: "Six biomarkers, exact SHAP attribution, PubMed grounding, and a cited free-LLM clinical synthesis.",
    icon: HeartPulse,
    href: "/studio/disease-triage",
    metric: "CVD AUC 0.764 · DM AUC 0.718",
    tone: "text-safe",
  },
  {
    code: "03",
    title: "Mutation Docking",
    description: "Compare WT EGFR with T790M side by side, inspect gatekeeper contact shifts, and fold custom sequences.",
    icon: Dna,
    href: "/studio/mutation-docking",
    metric: "Delta +0.64 kcal/mol",
    tone: "text-alert",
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

export function LandingPage() {
  return (
    <div className="relative min-h-screen overflow-x-hidden bg-canvas">
      <div className="pointer-events-none fixed inset-0 studio-grid opacity-70" />
      <div className="pointer-events-none fixed inset-x-0 top-0 h-[560px] bg-[radial-gradient(ellipse_at_top,rgba(56,189,248,0.10),transparent_62%)]" />

      <header className="fixed inset-x-0 top-0 z-50 border-b border-hairline/60 bg-canvas/70 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 lg:px-8">
          <Link to="/" className="group flex items-center gap-2.5">
            <span className="grid h-7 w-7 place-items-center rounded-md border border-accent/30 bg-accent/10">
              <Dna className="h-4 w-4 text-accent" />
            </span>
            <span className="text-sm font-semibold tracking-[0.16em]">
              BIOFORGE <span className="text-accent">AI</span>
            </span>
          </Link>
          <nav className="hidden items-center gap-7 text-xs text-muted md:flex">
            <a className="transition-colors hover:text-ink" href="#modules">Modules</a>
            <a className="transition-colors hover:text-ink" href="#benchmarks">Benchmarks</a>
            <a
              className="flex items-center gap-1.5 transition-colors hover:text-ink"
              href="https://github.com/shogun-support-99/bioforge-ai"
              target="_blank"
              rel="noreferrer"
            >
              <Github className="h-3.5 w-3.5" /> GitHub
            </a>
          </nav>
          <Button asChild size="sm">
            <Link to="/studio/hit-to-lead">
              Launch Studio <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </Button>
        </div>
      </header>

      <section className="relative flex min-h-screen items-center overflow-hidden">
        <div className="pointer-events-none absolute inset-y-0 right-0 w-full opacity-90 lg:w-[62%]">
          <HeroHelix3D className="h-full w-full" />
        </div>
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-canvas via-canvas/80 to-transparent lg:via-canvas/55" />
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-40 bg-gradient-to-t from-canvas to-transparent" />

        <div className="relative z-10 mx-auto w-full max-w-7xl px-5 pb-20 pt-32 lg:px-8">
          <div className="max-w-2xl animate-fade-up">
            <Badge tone="accent">
              <Sparkles className="h-3 w-3" /> UI v2 · Dark Precision Studio
            </Badge>
            <h1 className="mt-6 text-balance text-5xl font-semibold leading-[0.98] tracking-[-0.045em] md:text-7xl">
              Biology is a design space.
              <span className="block text-zinc-500">Forge it.</span>
            </h1>
            <p className="mt-7 max-w-xl text-pretty text-sm leading-7 text-muted md:text-base">
              A dark precision studio for hit-to-lead screening, explainable disease triage,
              and mutation-to-docking. Thirty-nine free models, one verified science engine.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-3">
              <Button asChild size="lg">
                <Link to="/studio/hit-to-lead">
                  Launch Studio <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
              <Button asChild size="lg" variant="secondary">
                <a href="#benchmarks">
                  View benchmarks <ArrowUpRight className="h-4 w-4" />
                </a>
              </Button>
            </div>

            <div className="mt-14 grid max-w-xl grid-cols-3 gap-4 border-t border-hairline pt-6">
              <div>
                <div className="eyebrow">Free models</div>
                <div className="mt-2 text-2xl font-semibold text-ink">
                  <NumberTicker value={39} suffix="" />
                </div>
                <div className="mt-1 font-mono text-[10px] text-zinc-600">3 providers</div>
              </div>
              <div>
                <div className="eyebrow">hERG AUC</div>
                <div className="mt-2 text-2xl font-semibold text-ink">
                  <NumberTicker value={0.868} decimals={3} />
                </div>
                <div className="mt-1 font-mono text-[10px] text-zinc-600">LightGBM</div>
              </div>
              <div>
                <div className="eyebrow">EGFR docking</div>
                <div className="mt-2 text-2xl font-semibold text-ink">
                  <NumberTicker value={-7.78} decimals={2} suffix=" kcal" />
                </div>
                <div className="mt-1 font-mono text-[10px] text-zinc-600">2ITY · Vina</div>
              </div>
            </div>
          </div>
        </div>

        <div className="absolute bottom-7 left-1/2 z-10 hidden -translate-x-1/2 items-center gap-2 font-mono text-[10px] uppercase tracking-[0.24em] text-zinc-600 md:flex">
          <span className="h-px w-8 bg-hairline" /> Scroll to explore
        </div>
      </section>

      <section id="modules" className="relative z-10 mx-auto max-w-7xl px-5 py-24 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="eyebrow">Studio modules</div>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight md:text-4xl">Three labs. One engine.</h2>
          </div>
          <p className="max-w-md text-xs leading-6 text-muted">
            Every screen reuses the tested v1 science modules; the new layer only changes how the work feels.
          </p>
        </div>

        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {MODULES.map((module) => {
            const Icon = module.icon;
            return (
              <Link key={module.code} to={module.href} className="group">
                <BorderBeam>
                  <Card className="h-full overflow-hidden transition-transform duration-300 group-hover:-translate-y-1">
                    <CardHeader>
                      <div className="flex items-center justify-between">
                        <span className={"grid h-9 w-9 place-items-center rounded-lg border border-hairline bg-black/20 " + module.tone}>
                          <Icon className="h-4 w-4" />
                        </span>
                        <span className="font-mono text-[10px] tracking-[0.2em] text-zinc-600">{module.code}</span>
                      </div>
                      <CardTitle className="mt-3 text-base">{module.title}</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <p className="min-h-[72px] text-xs leading-6 text-muted">{module.description}</p>
                      <div className="mt-5 flex items-center justify-between border-t border-hairline pt-4">
                        <span className="font-mono text-[10px] text-zinc-500">{module.metric}</span>
                        <ArrowUpRight className="h-4 w-4 text-zinc-500 transition-colors group-hover:text-accent" />
                      </div>
                    </CardContent>
                  </Card>
                </BorderBeam>
              </Link>
            );
          })}
        </div>
      </section>

      <section id="benchmarks" className="relative z-10 border-y border-hairline bg-panel/40">
        <div className="mx-auto max-w-7xl px-5 py-20 lg:px-8">
          <div className="eyebrow">Verified benchmarks</div>
          <h2 className="mt-3 text-2xl font-semibold tracking-tight md:text-3xl">Measured, not implied.</h2>
          <div className="mt-10 grid gap-px overflow-hidden rounded-xl border border-hairline bg-hairline sm:grid-cols-2 lg:grid-cols-3">
            {BENCHMARKS.map((item) => (
              <div key={item.label} className="bg-canvas p-6">
                <div className="font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-500">{item.label}</div>
                <div className="mt-3 text-3xl font-semibold text-ink mono-num">{item.value}</div>
                <div className="mt-1 text-[11px] text-zinc-600">{item.note}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer className="relative z-10 mx-auto flex max-w-7xl flex-col gap-4 px-5 py-10 text-[11px] text-zinc-600 sm:flex-row sm:items-center sm:justify-between lg:px-8">
        <span>BioForge AI · research demo, not medical advice.</span>
        <div className="flex items-center gap-5">
          <a className="transition-colors hover:text-muted" href="https://github.com/shogun-support-99/bioforge-ai" target="_blank" rel="noreferrer">
            Source
          </a>
          <Link className="transition-colors hover:text-muted" to="/studio/hit-to-lead">Studio</Link>
        </div>
      </footer>
    </div>
  );
}
