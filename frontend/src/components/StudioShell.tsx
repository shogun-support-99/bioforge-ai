import { useEffect, useMemo, useState } from "react";
import { Command } from "cmdk";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import {
  Activity,
  Atom,
  Boxes,
  Command as CommandIcon,
  Dna,
  FlaskConical,
  Github,
  HeartPulse,
  Home,
  MapPin,
  PanelLeftClose,
  PanelLeftOpen,
  Pill,
  Search,
  Sparkles,
  Waves,
} from "lucide-react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, type DossierLab, type Health } from "@/lib/api";
import { cn } from "@/lib/utils";
import { BioAgentDrawer } from "@/components/BioAgentDrawer";
import { DossierExport } from "@/components/DossierExport";
import { ThemeToggle, type BfTheme } from "@/components/ThemeToggle";

const NAV = [
  { to: "/studio/hit-to-lead", label: "Hit-to-Lead", code: "01", icon: FlaskConical, lab: "hit-to-lead" as DossierLab },
  { to: "/studio/disease-triage", label: "Disease Triage", code: "02", icon: HeartPulse, lab: "disease-triage" as DossierLab },
  { to: "/studio/mutation-docking", label: "Mutation 3D", code: "03", icon: Dna, lab: "mutation-docking" as DossierLab },
  { to: "/studio/drug-safety", label: "Drug Safety", code: "04", icon: Pill, lab: "drug-safety" as DossierLab },
];

const PRESETS = [
  { label: "Load EGFR / Gefitinib showcase", to: "/studio/hit-to-lead?preset=1" },
  { label: "Load high-risk cardiometabolic patient", to: "/studio/disease-triage?preset=high" },
  { label: "Open the 3-target mutation viewer", to: "/studio/mutation-docking?preset=1" },
  { label: "Load clopidogrel + PPI safety case", to: "/studio/drug-safety?preset=clopidogrel-poly" },
];

const ENGINES = [
  { name: "Molecular Docking", status: "Active", icon: Atom, tone: "text-safe" },
  { name: "Affinity Predictor", status: "98.2%", icon: Waves, tone: "text-accent" },
  { name: "Quantum Ensembles", status: "Idle", icon: Boxes, tone: "text-muted" },
];

export function StudioShell() {
  const [collapsed, setCollapsed] = useState(false);
  const [open, setOpen] = useState(false);
  const [agentOpen, setAgentOpen] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [theme, setTheme] = useState<BfTheme>(() => {
    const stored = typeof window !== "undefined" ? window.localStorage.getItem("bf-theme") : null;
    return stored === "abyssal" ? "abyssal" : "porcelain";
  });
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    window.localStorage.setItem("bf-theme", theme);
    document.documentElement.dataset.theme = theme;
    document.documentElement.classList.toggle("dark", theme === "abyssal");
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "abyssal" ? "#071014" : "#F2F5F8");
  }, [theme]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((value) => !value);
      }
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "j") {
        event.preventDefault();
        setAgentOpen((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    let alive = true;
    const load = () => {
      api
        .health()
        .then((value) => {
          if (alive) setHealth(value);
        })
        .catch(() => {
          if (alive) setHealth(null);
        });
    };
    load();
    const timer = window.setInterval(load, 30000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  const current = useMemo(
    () => NAV.find((item) => location.pathname.startsWith(item.to)) ?? NAV[0],
    [location.pathname]
  );

  return (
    <div data-theme={theme} className="relative min-h-screen bg-canvas">
      <div className="pointer-events-none fixed inset-0 fui-grid opacity-70" />

      <aside
        className={cn(
          "fixed bottom-3 left-3 top-3 z-40 flex w-[68px] flex-col rounded-[26px] bento-shell p-2 transition-[width] duration-300 md:w-[244px]",
          collapsed && "md:w-[76px]"
        )}
      >
        <Link to="/" className="flex h-[60px] items-center gap-2.5 px-1.5">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-canvas/60">
            <Dna className="h-5 w-5 text-ink" strokeWidth={1.5} />
          </span>
          <div className={cn("hidden min-w-0 md:block", collapsed && "md:hidden")}>
            <div className="truncate text-[13px] font-bold tracking-[0.01em]">BIOFORGE AI</div>
            <div className="truncate font-mono text-[8px] uppercase tracking-[0.14em] text-muted">
              Spatial clinical platform // lab_v4.8
            </div>
          </div>
        </Link>

        <div className={cn("mb-2 mt-1 hidden px-2.5 font-mono text-[8px] uppercase tracking-[0.22em] text-muted/70 md:block", collapsed && "md:hidden")}>
          Preclinical suite · v4.2.1
        </div>

        <nav className="flex flex-col gap-1.5">
          <NavLink
            to="/"
            className="group flex items-center gap-2.5 rounded-full border border-transparent px-2.5 py-2.5 text-[12px] text-muted transition-colors hover:border-hairline hover:text-ink md:px-3.5"
          >
            <Home className="h-4 w-4 shrink-0" />
            <span className={cn("hidden md:inline", collapsed && "md:hidden")}>Landing</span>
          </NavLink>

          {NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    "group relative flex items-center gap-2.5 rounded-full px-2.5 py-2.5 text-[12px] transition-all md:px-3.5",
                    isActive
                      ? "bg-violet text-canvas shadow-[0_10px_28px_-16px_rgba(124,108,246,0.9)]"
                      : "border border-hairline bg-canvas/50 text-muted hover:border-hairline-hover hover:text-ink"
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    <span
                      className={cn(
                        "grid h-5 w-5 shrink-0 place-items-center rounded-full border font-mono text-[8px]",
                        isActive ? "border-canvas/40" : "border-hairline text-muted"
                      )}
                    >
                      {item.code}
                    </span>
                    <span className={cn("hidden truncate md:inline", collapsed && "md:hidden")}>{item.label}</span>
                    <Icon className={cn("ml-auto hidden h-3.5 w-3.5 shrink-0 md:block", isActive ? "opacity-90" : "opacity-45", collapsed && "md:hidden")} />
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>

        <div className={cn("mt-auto hidden space-y-2 md:block", collapsed && "md:hidden")}>
          <div className="px-2 font-mono text-[8px] uppercase tracking-[0.2em] text-muted/70">AI modules · live engines</div>
          {ENGINES.map((engine) => {
            const Icon = engine.icon;
            return (
              <div key={engine.name} className="flex items-center gap-2 rounded-xl border border-hairline bg-canvas/40 px-2.5 py-2">
                <Icon className="h-3.5 w-3.5 text-accent" />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[10px] font-medium leading-4">{engine.name}</div>
                  <div className={cn("flex items-center gap-1.5 font-mono text-[8px] uppercase tracking-[0.12em]", engine.tone)}>
                    {engine.status === "Active" ? <span className="h-1 w-1 rounded-full bg-safe" /> : null}
                    {engine.status}
                  </div>
                </div>
              </div>
            );
          })}

          <div className="rounded-xl border border-hairline bg-canvas/40 px-2.5 py-2">
            <div className="flex items-center gap-1.5 font-mono text-[8px] uppercase tracking-[0.12em] text-muted">
              <MapPin className="h-3 w-3" /> Sys.loc
            </div>
            <div className="mt-0.5 font-mono text-[9px] text-ink">CH-ZH // 47°22' N, 8°32' E</div>
            <svg viewBox="0 0 120 22" className="mt-1 h-4 w-full" fill="none" aria-hidden="true">
              <path d="M0 16 L12 12 L24 15 L36 8 L50 12 L62 7 L76 11 L90 5 L104 9 L120 4" stroke="rgb(var(--bf-accent-rgb) / 0.6)" strokeWidth="1" />
            </svg>
            <div className="mt-0.5 flex items-center gap-1.5 font-mono text-[8px] uppercase tracking-[0.1em] text-safe">
              <span className="h-1 w-1 rounded-full bg-safe" /> Status: operational
            </div>
          </div>
        </div>

        <div className="mt-auto flex flex-col gap-1 border-t border-hairline pt-2 md:mt-2">
          <a
            href="https://github.com/shogun-support-99/bioforge-ai"
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-2.5 rounded-full px-2.5 py-2 text-[11px] text-muted transition-colors hover:text-ink md:px-3"
          >
            <Github className="h-4 w-4 shrink-0" />
            <span className={cn("hidden md:inline", collapsed && "md:hidden")}>Source</span>
          </a>
          <button
            type="button"
            onClick={() => setCollapsed((value) => !value)}
            className="flex items-center gap-2.5 rounded-full px-2.5 py-2 text-[11px] text-muted transition-colors hover:text-ink md:px-3"
            aria-label={collapsed ? "Expand rail" : "Collapse rail"}
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4 shrink-0" /> : <PanelLeftClose className="h-4 w-4 shrink-0" />}
            <span className={cn("hidden md:inline", collapsed && "md:hidden")}>Collapse rail</span>
          </button>
        </div>
      </aside>

      <div className={cn("relative min-h-screen pl-[80px] transition-[padding] duration-300 md:pl-[260px]", collapsed && "md:pl-[92px]")}>
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 bg-canvas/85 px-4 backdrop-blur-xl lg:px-7">
          <div className="flex min-w-0 items-center gap-2">
            <Link to="/" className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted hover:text-ink">
              Studio
            </Link>
            <span className="font-mono text-[9px] text-muted/50">/</span>
            <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">{current.code}</span>
            <span className="font-mono text-[9px] text-muted/50">/</span>
            <span className="truncate font-mono text-[9px] uppercase tracking-[0.16em] text-ink">{current.label}</span>
          </div>

          <div className="ml-auto flex items-center gap-2">
            <div className="hidden items-center gap-3 rounded-full border border-hairline bg-panel/70 px-3 py-1.5 font-mono text-[9px] text-muted lg:flex">
              <span className="flex items-center gap-1.5">
                <span className={cn("h-1.5 w-1.5 rounded-full", health ? "bg-safe shadow-[0_0_8px_rgba(16,185,129,0.7)]" : "bg-alert")} />
                {health ? health.free_models + " models" : "API offline"}
              </span>
              <span className="text-hairline">|</span>
              <span className="flex items-center gap-1">
                <Activity className="h-3 w-3" /> {health ? health.cpu_pct.toFixed(0) : "--"}%
              </span>
              <span className="flex items-center gap-1">
                <CommandIcon className="h-3 w-3" /> {health ? health.ram_used_gb.toFixed(1) : "--"} GB
              </span>
            </div>

            <button
              type="button"
              aria-label="BioAgent copilot"
              aria-expanded={agentOpen}
              onClick={() => setAgentOpen((value) => !value)}
              className="flex h-9 items-center gap-2 rounded-full bg-accent px-3.5 text-[11px] font-medium text-canvas transition-transform hover:-translate-y-0.5"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">BioAgent</span>
              <kbd className="hidden rounded border border-canvas/25 bg-canvas/15 px-1.5 py-0.5 font-mono text-[9px] sm:inline">⌘J</kbd>
            </button>

            <ThemeToggle theme={theme} onToggle={() => setTheme((value) => (value === "abyssal" ? "porcelain" : "abyssal"))} />

            <div className="hidden sm:block">
              <DossierExport
                lab={current.lab}
                formats={["pdf"]}
                title={current.label + " dossier"}
                context={{}}
                className="[&_button]:h-9 [&_button]:rounded-full [&_button]:px-3.5 [&_button]:text-[11px]"
              />
            </div>

            <button
              type="button"
              aria-label="Quick jump"
              onClick={() => setOpen(true)}
              className="grid h-9 w-9 place-items-center rounded-full border border-hairline bg-panel/70 text-muted transition-colors hover:text-ink"
            >
              <Search className="h-3.5 w-3.5" />
            </button>
          </div>
        </header>

        <main className="px-4 pb-12 pt-2 lg:px-7">
          <Outlet />
        </main>
      </div>

      <Command.Dialog
        open={open}
        onOpenChange={setOpen}
        label="Command palette"
        className="fixed left-1/2 top-[16%] z-[100] w-[min(92vw,560px)] -translate-x-1/2 overflow-hidden rounded-2xl border border-hairline bg-panel shadow-2xl"
      >
        <DialogPrimitive.Title className="sr-only">Command palette</DialogPrimitive.Title>
        <DialogPrimitive.Description className="sr-only">
          Jump to a studio module or load a preset.
        </DialogPrimitive.Description>
        <div className="flex items-center gap-2 border-b border-hairline px-4">
          <Search className="h-4 w-4 text-muted" />
          <Command.Input
            placeholder="Jump to a module or load a preset..."
            className="h-12 w-full bg-transparent text-sm text-ink placeholder:text-muted focus:outline-none"
          />
          <kbd className="rounded border border-hairline bg-canvas px-1.5 py-0.5 font-mono text-[9px] text-muted">ESC</kbd>
        </div>
        <Command.List className="max-h-[340px] overflow-y-auto p-2">
          <Command.Empty className="px-3 py-8 text-center text-xs text-muted">No matches.</Command.Empty>
          <Command.Group heading="Modules" className="px-1 py-1 text-[9px] uppercase tracking-[0.18em] text-muted">
            {NAV.map((item) => {
              const Icon = item.icon;
              return (
                <Command.Item
                  key={item.to}
                  value={item.code + " // " + item.label}
                  onSelect={() => {
                    navigate(item.to);
                    setOpen(false);
                  }}
                  className="mt-1 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 text-xs text-muted data-[selected=true]:bg-violet/10 data-[selected=true]:text-ink"
                >
                  <Icon className="h-4 w-4" />
                  <span className="font-mono text-[9px] text-muted">{item.code} //</span>
                  <span>{item.label}</span>
                </Command.Item>
              );
            })}
          </Command.Group>
          <Command.Separator className="my-1 h-px bg-hairline" />
          <Command.Group heading="Presets" className="px-1 py-1 text-[9px] uppercase tracking-[0.18em] text-muted">
            {PRESETS.map((preset) => (
              <Command.Item
                key={preset.to}
                value={preset.label}
                onSelect={() => {
                  navigate(preset.to);
                  setOpen(false);
                }}
                className="mt-1 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 text-xs text-muted data-[selected=true]:bg-violet/10 data-[selected=true]:text-ink"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-accent/70" />
                {preset.label}
              </Command.Item>
            ))}
          </Command.Group>
        </Command.List>
      </Command.Dialog>

      <BioAgentDrawer open={agentOpen} onClose={() => setAgentOpen(false)} />
    </div>
  );
}
