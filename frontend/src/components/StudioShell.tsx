import { useEffect, useMemo, useState } from "react";
import { Command } from "cmdk";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import {
  Activity,
  BookOpen,
  Command as CommandIcon,
  Copy,
  Dna,
  FlaskConical,
  Github,
  HeartPulse,
  Home,
  PanelLeftClose,
  PanelLeftOpen,
  Pill,
  Pin,
  Search,
  Sparkles,
} from "lucide-react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, type DossierLab, type Health } from "@/lib/api";
import { cn } from "@/lib/utils";
import { BioAgentDrawer } from "@/components/BioAgentDrawer";
import { CompareDrawer } from "@/components/CompareDrawer";
import { DossierExport } from "@/components/DossierExport";
import { GuidedTour } from "@/components/GuidedTour";
import { MethodsModal, type MethodsTab } from "@/components/MethodsModal";
import { ThemeToggle, type BfTheme } from "@/components/ThemeToggle";
import { useLabBench } from "@/context/LabBenchContext";
import { useAgentContext } from "@/lib/agentContext";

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

export function StudioShell() {
  const [collapsed, setCollapsed] = useState(false);
  const [open, setOpen] = useState(false);
  const [agentOpen, setAgentOpen] = useState(false);
  const [compareOpen, setCompareOpen] = useState(false);
  const [methodsOpen, setMethodsOpen] = useState(false);
  const [methodsTab, setMethodsTab] = useState<MethodsTab>("methods");
  const [copyNotice, setCopyNotice] = useState<string | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const bench = useLabBench();
  const agentContext = useAgentContext();
  const [theme, setTheme] = useState<BfTheme>(() => {
    const stored = typeof window !== "undefined" ? window.localStorage.getItem("bf-theme") : null;
    return stored === "carbon" ? "carbon" : "porcelain";
  });
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    window.localStorage.setItem("bf-theme", theme);
    document.documentElement.dataset.theme = theme;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "carbon" ? "#09090B" : "#F7F8FA");
  }, [theme]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const typing =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable);
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((value) => !value);
      }
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "j") {
        event.preventDefault();
        setAgentOpen((value) => !value);
      }
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "e") {
        event.preventDefault();
        const trigger = document.querySelector<HTMLButtonElement>("[data-dossier-export]");
        trigger?.click();
      }
      if (!typing && event.key === "?") {
        event.preventDefault();
        setMethodsTab("shortcuts");
        setMethodsOpen(true);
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

  async function copyShareLink() {
    const params = new URLSearchParams();
    const search = new URLSearchParams(location.search);
    if (current.to === "/studio/hit-to-lead") {
      if (agentContext.active_smiles) params.set("smiles", agentContext.active_smiles);
      if (agentContext.active_name) params.set("name", agentContext.active_name);
    } else if (current.to === "/studio/mutation-docking") {
      const target = (agentContext.active_target ?? "").toLowerCase();
      const key = target.includes("egfr")
        ? "egfr"
        : target.includes("braf")
          ? "braf"
          : target.includes("mpro")
            ? "mpro"
            : "";
      if (key) params.set("target", key);
      const mode = search.get("mode");
      if (mode) params.set("mode", mode);
    } else if (current.to === "/studio/drug-safety") {
      if (agentContext.active_drugs && agentContext.active_drugs.length) {
        params.set("drugs", agentContext.active_drugs.join(","));
      } else if (agentContext.active_drug) {
        params.set("drug", agentContext.active_drug);
      }
    } else if (current.to === "/studio/disease-triage") {
      const preset = search.get("preset");
      const model = search.get("model");
      if (preset) params.set("preset", preset);
      if (model) params.set("model", model);
    }
    const query = params.toString();
    const url = window.location.origin + current.to + (query ? "?" + query : "");
    try {
      await navigator.clipboard.writeText(url);
    } catch {
      const textarea = document.createElement("textarea");
      textarea.value = url;
      textarea.style.position = "fixed";
      textarea.style.opacity = "0";
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      textarea.remove();
    }
    setCopyNotice("Link copied · " + url.replace(window.location.origin, ""));
    window.setTimeout(() => setCopyNotice(null), 2600);
  }

  return (
    <div data-theme={theme} className="relative min-h-screen bg-canvas">
      <div className="pointer-events-none fixed inset-0 fui-grid opacity-50" />

      <aside
        className={cn(
          "fixed bottom-3 left-3 top-3 z-40 flex w-[68px] flex-col rounded-[14px] bento-shell p-2 transition-[width] duration-300 md:w-[212px]",
          collapsed && "md:w-[76px]"
        )}
      >
        <Link to="/" className="flex h-[56px] items-center gap-2.5 px-1.5">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-canvas/60">
            <Dna className="h-5 w-5 text-ink" strokeWidth={1.5} />
          </span>
          <div className={cn("hidden min-w-0 md:block", collapsed && "md:hidden")}>
            <div className="truncate text-[13px] font-bold tracking-[0.01em]">BIOFORGE AI</div>
            <div className="truncate font-mono text-[8px] uppercase tracking-[0.14em] text-muted">
              Spatial clinical platform
            </div>
          </div>
        </Link>

        <nav className="flex flex-col gap-1.5 mt-2">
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
                      ? "bg-accent text-canvas"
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
          <div className="flex items-center gap-1.5 rounded-full border border-hairline bg-panel/70 px-2.5 py-1.5 font-mono text-[8px] text-muted">
            <span className="flex items-center gap-1.5">
              <span className={cn("h-1.5 w-1.5 rounded-full", health ? "bg-safe" : "bg-alert")} />
              {health ? health.free_models + " models" : "API offline"}
            </span>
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

      <div className={cn("relative min-h-screen pl-[80px] transition-[padding] duration-300 md:pl-[228px]", collapsed && "md:pl-[92px]")}>
        <header className="sticky top-0 z-30 flex h-12 items-center gap-3 bg-canvas/85 px-3 backdrop-blur-xl lg:px-5">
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
            <div className="hidden items-center gap-3 rounded-full border border-hairline bg-panel/70 px-3 py-1.5 font-mono text-[8px] text-muted lg:flex">
              <span className="flex items-center gap-1.5">
                <span className={cn("h-1.5 w-1.5 rounded-full", health ? "bg-safe" : "bg-alert")} />
                {health ? health.free_models + " models" : "API offline"}
              </span>
            </div>

            <GuidedTour variant="studio" />

            <button
              type="button"
              data-testid="methods-button"
              onClick={() => {
                setMethodsTab("methods");
                setMethodsOpen(true);
              }}
              title="Methods, datasets and validation"
              className="flex h-9 items-center gap-1.5 rounded-full border border-hairline bg-panel/70 px-3 text-[10px] font-medium text-muted transition-colors hover:text-ink"
            >
              <BookOpen className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Methods</span>
            </button>

            <button
              type="button"
              data-testid="copy-link"
              onClick={() => void copyShareLink()}
              title="Copy a shareable link to this screen"
              className="flex h-9 items-center gap-1.5 rounded-full border border-hairline bg-panel/70 px-3 text-[10px] font-medium text-muted transition-colors hover:text-ink"
            >
              <Copy className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Copy Link</span>
            </button>

            <button
              type="button"
              data-testid="bench-pill"
              onClick={() => setCompareOpen(true)}
              title="Open the pinned Lab Bench comparison"
              className="flex h-9 items-center gap-1.5 rounded-full border border-hairline bg-panel/70 px-3 text-[10px] font-medium text-muted transition-colors hover:border-accent/40 hover:text-accent"
            >
              <Pin className="h-3.5 w-3.5" />
              <span>Bench ({bench.count})</span>
            </button>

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

            <ThemeToggle theme={theme} onToggle={() => setTheme((value) => (value === "carbon" ? "porcelain" : "carbon"))} />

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

        <main className="px-3 pb-8 pt-2 lg:px-5">
          <Outlet />
        </main>
      </div>

      <Command.Dialog
        open={open}
        onOpenChange={setOpen}
        label="Command palette"
        className="fixed left-1/2 top-[14%] z-[100] w-[min(92vw,520px)] -translate-x-1/2 overflow-hidden rounded-2xl border border-hairline bg-panel shadow-2xl"
      >
        <DialogPrimitive.Title className="sr-only">Command palette</DialogPrimitive.Title>
        <DialogPrimitive.Description className="sr-only">
          Jump to a module or load a preset.
        </DialogPrimitive.Description>
        <div className="flex items-center gap-2 border-b border-hairline px-4">
          <Search className="h-4 w-4 text-muted" />
          <Command.Input
            placeholder="Jump to a module or load a preset..."
            className="h-11 w-full bg-transparent text-sm text-ink placeholder:text-muted focus:outline-none"
          />
          <kbd className="rounded border border-hairline bg-canvas px-1.5 py-0.5 font-mono text-[9px] text-muted">ESC</kbd>
        </div>
        <Command.List className="max-h-[320px] overflow-y-auto p-2">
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
                  className="mt-1 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 text-xs text-muted data-[selected=true]:bg-accent/10 data-[selected=true]:text-ink"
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
                className="mt-1 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 text-xs text-muted data-[selected=true]:bg-accent/10 data-[selected=true]:text-ink"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-accent/70" />
                {preset.label}
              </Command.Item>
            ))}
          </Command.Group>
        </Command.List>
      </Command.Dialog>

      <CompareDrawer open={compareOpen} onClose={() => setCompareOpen(false)} />

      <MethodsModal
        open={methodsOpen}
        tab={methodsTab}
        onClose={() => setMethodsOpen(false)}
        onTab={setMethodsTab}
      />

      {copyNotice && (
        <div
          role="status"
          aria-live="polite"
          className="fixed bottom-4 right-4 z-[120] max-w-[min(92vw,420px)] truncate rounded-full border border-safe/40 bg-panel px-3.5 py-2 font-mono text-[10px] text-safe shadow-2xl"
        >
          {copyNotice}
        </div>
      )}

      <BioAgentDrawer open={agentOpen} onClose={() => setAgentOpen(false)} />
    </div>
  );
}
