import { useEffect, useMemo, useState } from "react";
import { Command } from "cmdk";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import {
  BookOpen,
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
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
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
    if (meta) meta.setAttribute("content", theme === "carbon" ? "#09090B" : "#FAFAFA");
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
    <TooltipProvider delayDuration={250}>
      <div data-theme={theme} className="relative min-h-screen bg-canvas">
        <aside
          className={cn(
            "fixed inset-y-0 left-0 z-40 flex w-[68px] flex-col border-r border-hairline bg-panel transition-[width] duration-200 md:w-[236px]",
            collapsed && "md:w-[76px]"
          )}
        >
          <Link to="/" aria-label="BioForge AI home" className="flex h-16 shrink-0 items-center gap-2.5 border-b border-hairline px-4">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-hairline bg-elevated">
              <Dna className="h-[18px] w-[18px] text-ink" strokeWidth={1.5} />
            </span>
            <div className={cn("hidden min-w-0 md:block", collapsed && "md:hidden")}>
              <div className="truncate text-[12px] font-bold tracking-[0.08em]">BIOFORGE AI</div>
              <div className="truncate text-[9px] font-medium text-muted">Discovery workstation</div>
            </div>
          </Link>

          <nav className="flex-1 px-2 py-3 md:px-3" aria-label="Studio modules">
            <div className={cn("hidden px-2 pb-2 pt-1 text-[9px] font-semibold uppercase tracking-[0.12em] text-muted md:block", collapsed && "md:hidden")}>
              Workspace
            </div>
            <NavLink
              to="/"
              aria-label="Landing"
              className="group flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-xs font-medium text-muted transition-colors hover:bg-elevated hover:text-ink"
            >
              <Home className="h-4 w-4 shrink-0" strokeWidth={1.5} />
              <span className={cn("hidden md:inline", collapsed && "md:hidden")}>Landing</span>
            </NavLink>

            <div className={cn("mt-4 hidden px-2 pb-2 text-[9px] font-semibold uppercase tracking-[0.12em] text-muted md:block", collapsed && "md:hidden")}>
              Modules
            </div>
            <div className="mt-1 space-y-1">
              {NAV.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    aria-label={item.label}
                    className={({ isActive }) =>
                      cn(
                        "group flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-xs font-medium transition-colors",
                        isActive
                          ? "border border-accent/20 bg-accent/10 text-ink"
                          : "border border-transparent text-muted hover:bg-elevated hover:text-ink"
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <Icon className={cn("h-4 w-4 shrink-0", isActive ? "text-accent-strong" : "text-muted")} strokeWidth={1.5} />
                        <span className={cn("hidden truncate md:inline", collapsed && "md:hidden")}>{item.label}</span>
                        <span
                          className={cn(
                            "mono-num ml-auto hidden text-[9px] md:inline",
                            isActive ? "text-accent-strong" : "text-muted",
                            collapsed && "md:hidden"
                          )}
                        >
                          {item.code}
                        </span>
                      </>
                    )}
                  </NavLink>
                );
              })}
            </div>
          </nav>

          <div className="mt-auto border-t border-hairline p-2 md:p-3">
            <button
              type="button"
              data-testid="bench-pill"
              onClick={() => setCompareOpen(true)}
              title="Open the pinned Lab Bench comparison"
              aria-label={"Open Lab Bench, " + bench.count + " pinned"}
              className="flex h-9 w-full items-center gap-2 rounded-lg border border-hairline bg-elevated/60 px-2.5 text-[11px] font-medium text-muted transition-colors hover:border-accent/30 hover:text-ink"
            >
              <Pin className="h-4 w-4 shrink-0" strokeWidth={1.5} />
              <span className={cn("hidden truncate md:inline", collapsed && "md:hidden")}>Lab Bench</span>
              <span className="mono-num ml-auto rounded bg-panel px-1.5 py-0.5 text-[9px] text-ink">
                {bench.count}
              </span>
            </button>

            <div className={cn("mt-2 hidden items-center gap-2 px-2 py-1 text-[9px] font-medium text-muted md:flex", collapsed && "md:hidden")}>
              <span className={cn("h-1.5 w-1.5 rounded-full", health ? "bg-safe" : "bg-amber")} />
              {health ? "Science API online" : "Science API unavailable"}
            </div>

            <div className="mt-2 flex items-center justify-between gap-1">
              <a
                href="https://github.com/shogun-support-99/bioforge-ai"
                target="_blank"
                rel="noreferrer"
                aria-label="Source on GitHub"
                className="grid h-8 w-8 place-items-center rounded-md text-muted transition-colors hover:bg-elevated hover:text-ink"
              >
                <Github className="h-4 w-4" strokeWidth={1.5} />
              </a>
              <button
                type="button"
                onClick={() => setCollapsed((value) => !value)}
                className="hidden h-8 w-8 place-items-center rounded-md text-muted transition-colors hover:bg-elevated hover:text-ink md:grid"
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              >
                {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
              </button>
            </div>
          </div>
        </aside>

        <div className={cn("relative min-h-screen pl-[68px] transition-[padding] duration-200 md:pl-[236px]", collapsed && "md:pl-[76px]")}>
          <header className="sticky top-0 z-30 border-b border-hairline bg-canvas/90 backdrop-blur-xl">
            <div className="flex h-14 items-center gap-2 px-4 lg:px-6">
              <div className="flex min-w-0 items-center gap-2">
                <Link to="/" className="hidden text-[11px] font-medium text-muted transition-colors hover:text-ink sm:inline">
                  Studio
                </Link>
                <span className="hidden text-muted/50 sm:inline">/</span>
                <span className="truncate text-[13px] font-semibold tracking-tight text-ink">{current.label}</span>
              </div>

              <div className="ml-auto flex items-center gap-1.5">
                <GuidedTour variant="studio" />

                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  data-testid="methods-button"
                  onClick={() => {
                    setMethodsTab("methods");
                    setMethodsOpen(true);
                  }}
                  title="Methods, datasets and validation"
                  className="h-9 px-2.5"
                >
                  <BookOpen className="h-4 w-4" strokeWidth={1.5} />
                  <span className="hidden xl:inline">Methods</span>
                </Button>

                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      data-testid="copy-link"
                      onClick={() => void copyShareLink()}
                      aria-label="Copy a shareable link to this screen"
                      className="h-9 px-2.5"
                    >
                      <Copy className="h-4 w-4" strokeWidth={1.5} />
                      <span className="hidden xl:inline">Copy Link</span>
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>Copy a shareable link</TooltipContent>
                </Tooltip>

                <Button
                  type="button"
                  size="sm"
                  aria-label="BioAgent copilot"
                  aria-expanded={agentOpen}
                  onClick={() => setAgentOpen((value) => !value)}
                  className="h-9 px-3"
                >
                  <Sparkles className="h-4 w-4" strokeWidth={1.5} />
                  <span className="hidden sm:inline">BioAgent</span>
                </Button>

                <ThemeToggle theme={theme} onToggle={() => setTheme((value) => (value === "carbon" ? "porcelain" : "carbon"))} />

                <div className="hidden lg:block">
                  <DossierExport
                    lab={current.lab}
                    formats={["pdf"]}
                    title={current.label + " dossier"}
                    context={{}}
                    className="[&_button]:h-9 [&_button]:px-3"
                  />
                </div>

                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button
                      type="button"
                      variant="secondary"
                      size="icon"
                      aria-label="Command palette"
                      onClick={() => setOpen(true)}
                      className="h-9 w-9"
                    >
                      <Search className="h-4 w-4" strokeWidth={1.5} />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>Jump to a module · ⌘K</TooltipContent>
                </Tooltip>
              </div>
            </div>
          </header>

          <main className="px-4 pb-10 pt-5 lg:px-6">
            <Outlet />
          </main>
        </div>

        <Command.Dialog
          open={open}
          onOpenChange={setOpen}
          label="Command palette"
          className="fixed left-1/2 top-[14%] z-[120] w-[min(92vw,540px)] -translate-x-1/2 overflow-hidden rounded-xl border border-hairline bg-panel shadow-panel"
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
            <kbd className="rounded border border-hairline bg-elevated px-1.5 py-0.5 text-[9px] text-muted">ESC</kbd>
          </div>
          <Command.List className="max-h-[340px] overflow-y-auto p-2">
            <Command.Empty className="px-3 py-8 text-center text-xs text-muted">No matches.</Command.Empty>
            <Command.Group heading="Modules" className="px-1 py-1 text-[9px] font-semibold uppercase tracking-[0.1em] text-muted">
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
                    className="mt-1 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 text-xs text-muted data-[selected=true]:bg-elevated data-[selected=true]:text-ink"
                  >
                    <Icon className="h-4 w-4" strokeWidth={1.5} />
                    <span className="mono-num text-[9px] text-muted">{item.code}</span>
                    <span>{item.label}</span>
                  </Command.Item>
                );
              })}
            </Command.Group>
            <Command.Separator className="my-1 h-px bg-hairline" />
            <Command.Group heading="Presets" className="px-1 py-1 text-[9px] font-semibold uppercase tracking-[0.1em] text-muted">
              {PRESETS.map((preset) => (
                <Command.Item
                  key={preset.to}
                  value={preset.label}
                  onSelect={() => {
                    navigate(preset.to);
                    setOpen(false);
                  }}
                  className="mt-1 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 text-xs text-muted data-[selected=true]:bg-elevated data-[selected=true]:text-ink"
                >
                  <span className="h-1.5 w-1.5 rounded-full bg-accent" />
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
            className="fixed bottom-4 right-4 z-[120] max-w-[min(92vw,420px)] truncate rounded-lg border border-safe/30 bg-panel px-3.5 py-2 text-[11px] font-medium text-safe shadow-panel"
          >
            {copyNotice}
          </div>
        )}

        <BioAgentDrawer open={agentOpen} onClose={() => setAgentOpen(false)} />
      </div>
    </TooltipProvider>
  );
}
