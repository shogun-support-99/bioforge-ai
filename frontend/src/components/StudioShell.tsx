import { useEffect, useMemo, useRef, useState } from "react";
import { Command } from "cmdk";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import {
  BookOpen,
  Copy,
  Dna,
  FileDown,
  FlaskConical,
  Github,
  HeartPulse,
  Home,
  Loader2,
  PanelLeftClose,
  PanelLeftOpen,
  Pill,
  Pin,
  Search,
  Menu,
  X,
  Sparkles,
  ShieldCheck,
} from "lucide-react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, type DossierLab, type Health, type PaletteGroup, type PaletteItem, type PaletteSearchResult } from "@/lib/api";
import { cn } from "@/lib/utils";
import { BioAgentDrawer } from "@/components/BioAgentDrawer";
import { CompareDrawer } from "@/components/CompareDrawer";
import { DiscoveryStories } from "@/components/DiscoveryStories";
import { DossierExport } from "@/components/DossierExport";
import { GuidedTour } from "@/components/GuidedTour";
import { MethodsModal, type MethodsTab } from "@/components/MethodsModal";
import { VerifySourceDrawer } from "@/components/VerifySourceDrawer";
import { ThemeToggle } from "@/components/ThemeToggle";
import { useTheme } from "@/context/ThemeContext";
import { Button } from "@/components/ui/button";
import { SlidingPill } from "@/components/ui/sliding-pill";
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
  const [verifyOpen, setVerifyOpen] = useState(false);
  const [onePageBusy, setOnePageBusy] = useState(false);
  const [copyNotice, setCopyNotice] = useState<string | null>(null);
  const [paletteGroups, setPaletteGroups] = useState<PaletteGroup[]>([]);
  const [paletteResults, setPaletteResults] = useState<PaletteSearchResult[] | null>(null);
  const [paletteQuery, setPaletteQuery] = useState("");
  const [paletteActive, setPaletteActive] = useState("");
  const [paletteBusy, setPaletteBusy] = useState(false);
  const [paletteError, setPaletteError] = useState<string | null>(null);
  const [paletteEngine, setPaletteEngine] = useState("rust-pyo3");
  const [autoBenchmark, setAutoBenchmark] = useState(false);
  const paletteSeq = useRef(0);
  const [health, setHealth] = useState<Health | null>(null);
  const bench = useLabBench();
  const agentContext = useAgentContext();
  const { theme, toggleTheme } = useTheme();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(() => typeof window !== "undefined" && window.matchMedia("(max-width: 767px)").matches);
  const sidebarRef = useRef<HTMLElement>(null);
  const navPillRef = useRef<HTMLDivElement>(null);
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    const media = window.matchMedia("(max-width: 767px)");
    const update = () => setIsMobile(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    setMobileNavOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const sidebar = sidebarRef.current;
    if (!sidebar) return;
    if (isMobile && !mobileNavOpen) sidebar.setAttribute("inert", "");
    else sidebar.removeAttribute("inert");
  }, [isMobile, mobileNavOpen]);

  useEffect(() => {
    if (!mobileNavOpen) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [mobileNavOpen]);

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
      if (event.key === "Escape") setMobileNavOpen(false);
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

  async function downloadOnePage() {
    setOnePageBusy(true);
    try {
      const { blob, filename } = await api.onepageDossier({
        lab: current.lab,
        title: current.label + " one-page dossier",
        context: {},
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 4000);
    } catch {
      setCopyNotice("One-page dossier export failed.");
      window.setTimeout(() => setCopyNotice(null), 3200);
    } finally {
      setOnePageBusy(false);
    }
  }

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


  useEffect(() => {
    if (!open) return;
    let alive = true;
    api
      .systemPalette()
      .then((value) => {
        if (alive) setPaletteGroups(value.groups);
      })
      .catch(() => {
        if (alive) setPaletteError("Palette index unavailable");
      });
    return () => {
      alive = false;
    };
  }, [open]);

  useEffect(() => {
    if (!open) {
      setPaletteQuery("");
      setPaletteResults(null);
      setPaletteBusy(false);
      return;
    }
    const query = paletteQuery.trim();
    if (!query) {
      setPaletteResults(null);
      setPaletteBusy(false);
      return;
    }
    const seq = ++paletteSeq.current;
    setPaletteBusy(true);
    setPaletteError(null);
    const timer = window.setTimeout(() => {
      api
        .systemPaletteSearch({ query, limit: 30 })
        .then((value) => {
          if (seq !== paletteSeq.current) return;
          setPaletteResults(value.results);
          setPaletteEngine(value.compute_engine + " · " + value.compute_ms.toFixed(2) + " ms");
        })
        .catch((error) => {
          if (seq === paletteSeq.current) {
            setPaletteError(error instanceof Error ? error.message : "Palette search failed");
          }
        })
        .finally(() => {
          if (seq === paletteSeq.current) setPaletteBusy(false);
        });
    }, 110);
    return () => window.clearTimeout(timer);
  }, [paletteQuery, open]);

  const paletteSections = useMemo(() => {
    if (!paletteQuery.trim()) {
      return paletteGroups.map((group) => ({ key: group.key, label: group.label, items: group.items as PaletteItem[] }));
    }
    // Ranked flat list: keep the Rust score order instead of re-bucketing by group.
    return [{ key: "results", label: "Best matches", items: (paletteResults ?? []) as PaletteItem[] }];
  }, [paletteGroups, paletteResults, paletteQuery]);

  useEffect(() => {
    const first = paletteQuery.trim()
      ? paletteResults?.[0]?.id
      : paletteGroups[0]?.items?.[0]?.id;
    setPaletteActive(first ?? "");
  }, [paletteQuery, paletteResults, paletteGroups]);

  function runPaletteAction(item: PaletteItem) {
    setOpen(false);
    const action = item.action;
    switch (action.type) {
      case "navigate":
        navigate(action.to);
        break;
      case "benchmark":
        setMethodsTab("methods");
        setAutoBenchmark(true);
        setMethodsOpen(true);
        break;
      case "onepage":
        void downloadOnePage();
        break;
      case "theme":
        toggleTheme();
        break;
      case "methods":
        setMethodsTab("methods");
        setMethodsOpen(true);
        break;
      case "verify":
        setVerifyOpen(true);
        break;
      case "copy":
        void copyShareLink();
        break;
      case "agent":
        setAgentOpen(true);
        break;
      case "bench":
        setCompareOpen(true);
        break;
      case "tour":
        window.setTimeout(() => {
          document.querySelector<HTMLButtonElement>('[data-testid="quick-tour"]')?.click();
        }, 80);
        break;
    }
  }

  return (
    <TooltipProvider delayDuration={250}>
      <div className="relative min-h-screen bg-canvas">
        {isMobile && mobileNavOpen && (
          <button
            type="button"
            aria-label="Close studio navigation overlay"
            onClick={() => setMobileNavOpen(false)}
            className="bf-overlay-fade fixed inset-0 z-40 bg-overlay/35 backdrop-blur-[2px] md:hidden"
          />
        )}
        <aside
          ref={sidebarRef}
          id="studio-navigation"
          aria-label="Studio navigation"
          aria-hidden={isMobile && !mobileNavOpen ? true : undefined}
          className={cn(
            "fixed inset-y-0 left-0 z-50 flex w-[min(84vw,280px)] flex-col border-r border-hairline bg-panel shadow-panel transition-transform duration-300 md:z-40 md:w-[236px] md:translate-x-0 md:shadow-none",
            mobileNavOpen ? "translate-x-0" : "-translate-x-full",
            isMobile && mobileNavOpen && "bf-mobile-drawer",
            collapsed && "md:w-[76px]"
          )}
        >
          <button
            type="button"
            aria-label="Close studio navigation"
            onClick={() => setMobileNavOpen(false)}
            className="absolute right-3 top-3.5 grid h-9 w-9 place-items-center rounded-lg border border-hairline text-muted hover:bg-elevated hover:text-ink md:hidden"
          >
            <X className="h-4 w-4" />
          </button>
          <Link to="/" aria-label="BioForge AI home" className="flex h-16 shrink-0 items-center gap-2.5 border-b border-hairline px-4 pr-12 md:pr-4">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-hairline bg-elevated">
              <Dna className="h-[18px] w-[18px] text-ink" strokeWidth={1.5} />
            </span>
            <div className={cn("block min-w-0", collapsed && "md:hidden")}>
              <div className="truncate text-[12px] font-bold tracking-[0.08em]">BIOFORGE AI</div>
              <div className="truncate text-[9px] font-medium text-muted">Discovery workstation</div>
            </div>
          </Link>

          <nav className="flex-1 px-2 py-3 md:px-3" aria-label="Studio modules">
            <div className={cn("block px-2 pb-2 pt-1 text-[9px] font-semibold uppercase tracking-[0.12em] text-muted", collapsed && "md:hidden")}>
              Workspace
            </div>
            <NavLink
              to="/"
              aria-label="Landing"
              className="group flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-xs font-medium text-muted transition-colors hover:bg-elevated hover:text-ink"
            >
              <Home className="h-4 w-4 shrink-0" strokeWidth={1.5} />
              <span className={cn("inline", collapsed && "md:hidden")}>Landing</span>
            </NavLink>

            <div className={cn("mt-4 hidden px-2 pb-2 text-[9px] font-semibold uppercase tracking-[0.12em] text-muted md:block", collapsed && "md:hidden")}>
              Modules
            </div>
            <div ref={navPillRef} className="bf-pill-group mt-1 space-y-1">
              <SlidingPill containerRef={navPillRef} />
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
                          ? "border border-transparent text-ink"
                          : "border border-transparent text-muted hover:bg-elevated hover:text-ink"
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <Icon className={cn("h-4 w-4 shrink-0", isActive ? "text-accent-strong" : "text-muted")} strokeWidth={1.5} />
                        <span className={cn("inline truncate", collapsed && "md:hidden")}>{item.label}</span>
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

          <div className="mt-auto border-t border-hairline p-2 md:hidden">
            <button
              type="button"
              data-testid="mobile-methods-button"
              onClick={() => {
                setMethodsTab("methods");
                setMethodsOpen(true);
              }}
              className="flex h-9 w-full items-center gap-2 rounded-lg px-2.5 text-[11px] font-medium text-muted transition-colors hover:bg-elevated hover:text-ink"
            >
              <BookOpen className="h-4 w-4 shrink-0" strokeWidth={1.5} /> Methods & validation
            </button>
            <button
              type="button"
              data-testid="mobile-copy-link"
              onClick={() => void copyShareLink()}
              className="flex h-9 w-full items-center gap-2 rounded-lg px-2.5 text-[11px] font-medium text-muted transition-colors hover:bg-elevated hover:text-ink"
            >
              <Copy className="h-4 w-4 shrink-0" strokeWidth={1.5} /> Copy shareable link
            </button>
            <button
              type="button"
              data-testid="mobile-verify"
              onClick={() => {
                setMobileNavOpen(false);
                setVerifyOpen(true);
              }}
              className="flex h-9 w-full items-center gap-2 rounded-lg px-2.5 text-[11px] font-medium text-muted transition-colors hover:bg-elevated hover:text-ink"
            >
              <ShieldCheck className="h-4 w-4 shrink-0" strokeWidth={1.5} /> Verify source
            </button>
            <button
              type="button"
              data-testid="mobile-onepage"
              onClick={() => {
                setMobileNavOpen(false);
                void downloadOnePage();
              }}
              className="flex h-9 w-full items-center gap-2 rounded-lg px-2.5 text-[11px] font-medium text-muted transition-colors hover:bg-elevated hover:text-ink"
            >
              <FileDown className="h-4 w-4 shrink-0" strokeWidth={1.5} /> 1-Page lab dossier
            </button>
          </div>

          <div className="border-t border-hairline p-2 md:mt-auto md:p-3">
            <button
              type="button"
              data-testid="bench-pill"
              onClick={() => setCompareOpen(true)}
              title="Open the pinned Lab Bench comparison"
              aria-label={"Open Lab Bench, " + bench.count + " pinned"}
              className="flex h-9 w-full items-center gap-2 rounded-lg border border-hairline bg-elevated/60 px-2.5 text-[11px] font-medium text-muted transition-colors hover:border-accent/30 hover:text-ink"
            >
              <Pin className="h-4 w-4 shrink-0" strokeWidth={1.5} />
              <span className={cn("inline truncate", collapsed && "md:hidden")}>Lab Bench</span>
              <span className="mono-num ml-auto rounded bg-panel px-1.5 py-0.5 text-[9px] text-ink">
                {bench.count}
              </span>
            </button>

            <div className={cn("mt-2 flex items-center gap-2 px-2 py-1 text-[9px] font-medium text-muted", collapsed && "md:hidden")}>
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

        <div className={cn("relative min-h-screen pl-0 transition-[padding] duration-200 md:pl-[236px]", collapsed && "md:pl-[76px]")}>
          <header className="sticky top-0 z-30 border-b border-hairline bg-canvas/90 backdrop-blur-xl">
            <div className="flex h-14 items-center gap-2 px-3 sm:px-4 lg:px-6">
              <Button
                type="button"
                variant="secondary"
                size="icon"
                aria-label="Open studio navigation"
                aria-controls="studio-navigation"
                aria-expanded={mobileNavOpen}
                onClick={() => setMobileNavOpen(true)}
                className="h-9 w-9 shrink-0 md:hidden"
              >
                <Menu className="h-4 w-4" />
              </Button>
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
                  data-testid="onepage-button"
                  onClick={() => void downloadOnePage()}
                  disabled={onePageBusy}
                  title="Download a 1-page lab dossier PDF"
                  aria-label="Download the 1-page lab dossier"
                  className="hidden h-9 w-9 lg:inline-flex"
                >
                  <FileDown className="h-4 w-4" strokeWidth={1.5} />
                </Button>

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
                  className="hidden h-9 px-2.5 md:inline-flex"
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
                      title="Copy a shareable link"
                      className="hidden h-9 w-9 md:inline-flex"
                    >
                      <Copy className="h-4 w-4" strokeWidth={1.5} />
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

                <ThemeToggle theme={theme} onToggle={toggleTheme} />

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

          <DiscoveryStories variant="strip" />

          <main className="px-4 pb-10 pt-5 lg:px-6">
            <Outlet />
          </main>
        </div>

        <Command.Dialog
          open={open}
          onOpenChange={setOpen}
          label="Command palette"
          shouldFilter={false}
          value={paletteActive}
          onValueChange={setPaletteActive}
          className="fixed left-1/2 top-[12%] z-[120] w-[min(94vw,600px)] -translate-x-1/2 overflow-hidden rounded-xl border border-hairline bg-panel shadow-panel"
        >
          <DialogPrimitive.Title className="sr-only">Command palette</DialogPrimitive.Title>
          <DialogPrimitive.Description className="sr-only">
            Search Studio actions, modules, targets, discovery stories and FDA reference drugs.
          </DialogPrimitive.Description>
          <div className="flex items-center gap-2 border-b border-hairline px-4">
            <Search className="h-4 w-4 text-muted" />
            <Command.Input
              value={paletteQuery}
              onValueChange={setPaletteQuery}
              placeholder="Search actions, targets, drugs..."
              className="h-11 w-full bg-transparent text-sm text-ink placeholder:text-muted focus:outline-none"
            />
            {paletteBusy ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin text-accent-strong" />
            ) : (
              <kbd className="rounded border border-hairline bg-elevated px-1.5 py-0.5 text-[9px] text-muted">ESC</kbd>
            )}
          </div>
          <div className="flex items-center justify-between border-b border-hairline bg-canvas/50 px-4 py-1.5 font-mono text-[8px] uppercase tracking-[0.12em] text-muted">
            <span data-testid="palette-engine">
              {paletteQuery.trim() ? paletteEngine : paletteGroups.reduce((total, group) => total + group.items.length, 0) + " indexed"}
            </span>
            <span>↑↓ navigate · ↵ run</span>
          </div>
          <Command.List className="max-h-[380px] overflow-y-auto p-2">
            <Command.Empty className="px-3 py-8 text-center text-xs text-muted">No matches.</Command.Empty>
            {paletteError && <div className="px-3 py-2 text-[10px] text-alert">{paletteError}</div>}
            {paletteSections.map((section) => (
              <Command.Group
                key={section.key}
                heading={section.label}
                className="px-1 py-1 text-[9px] font-semibold uppercase tracking-[0.1em] text-muted"
              >
                {section.items.map((item) => (
                  <Command.Item
                    key={item.id}
                    value={item.id}
                    onSelect={() => runPaletteAction(item)}
                    className="mt-1 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-xs text-muted data-[selected=true]:bg-elevated data-[selected=true]:text-ink"
                  >
                    <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[11px] font-medium text-ink">{item.label}</span>
                      <span className="block truncate text-[9px] text-muted">{item.subtitle}</span>
                    </span>
                    {(item as PaletteSearchResult).match && (item as PaletteSearchResult).match !== "index" ? (
                      <span className="flex shrink-0 flex-col items-end gap-1">
                        <span className="rounded border border-hairline bg-canvas/60 px-1.5 py-0.5 font-mono text-[7px] uppercase tracking-[0.08em] text-muted">
                          {(item as PaletteSearchResult).match}
                        </span>
                        <span className="font-mono text-[7px] uppercase tracking-[0.08em] text-muted/70">{item.category}</span>
                      </span>
                    ) : null}
                  </Command.Item>
                ))}
              </Command.Group>
            ))}
          </Command.List>
        </Command.Dialog>

        <CompareDrawer open={compareOpen} onClose={() => setCompareOpen(false)} />

        <MethodsModal
          open={methodsOpen}
          tab={methodsTab}
          autoRunBenchmark={autoBenchmark}
          onClose={() => {
            setMethodsOpen(false);
            setAutoBenchmark(false);
          }}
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
