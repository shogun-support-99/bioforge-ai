import { useEffect, useState } from "react";
import { Command } from "cmdk";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import {
  Activity,
  Command as CommandIcon,
  Dna,
  FlaskConical,
  Github,
  HeartPulse,
  Home,
  PanelLeftClose,
  PanelLeftOpen,
  Pill,
  Search,
  Sparkles,
} from "lucide-react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, type Health } from "@/lib/api";
import { cn } from "@/lib/utils";
import { BioAgentDrawer } from "@/components/BioAgentDrawer";
import { Badge } from "@/components/ui/badge";

const NAV = [
  { to: "/studio/hit-to-lead", label: "Hit-to-Lead Lab", code: "01", icon: FlaskConical },
  { to: "/studio/disease-triage", label: "Disease Triage", code: "02", icon: HeartPulse },
  { to: "/studio/mutation-docking", label: "Contact Inspector", code: "03", icon: Dna },
  { to: "/studio/drug-safety", label: "Drug Safety", code: "04", icon: Pill },
];

const PRESETS = [
  { label: "Load EGFR / Gefitinib showcase", to: "/studio/hit-to-lead?preset=1" },
  { label: "Load high-risk cardiometabolic patient", to: "/studio/disease-triage?preset=high" },
  { label: "Open the 3-target contact inspector", to: "/studio/mutation-docking?preset=1" },
  { label: "Load clopidogrel + PPI safety case", to: "/studio/drug-safety?preset=clopidogrel-poly" },
];

export function StudioShell() {
  const [collapsed, setCollapsed] = useState(false);
  const [open, setOpen] = useState(false);
  const [agentOpen, setAgentOpen] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const location = useLocation();
  const navigate = useNavigate();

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

  const current = NAV.find((item) => location.pathname.startsWith(item.to)) ?? NAV[0];

  return (
    <div className="min-h-screen bg-canvas">
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-16 flex-col border-r border-hairline bg-panel/85 backdrop-blur-xl transition-[width] duration-300",
          collapsed ? "md:w-16" : "md:w-[220px]"
        )}
      >
        <div className="flex h-14 items-center gap-2.5 border-b border-hairline px-3">
          <Link to="/" className="grid h-8 w-8 shrink-0 place-items-center rounded-md border border-accent/30 bg-accent/10">
            <Dna className="h-4 w-4 text-accent" />
          </Link>
          <div className={cn("hidden min-w-0 md:block", collapsed && "md:hidden")}>
            <div className="truncate text-[11px] font-semibold tracking-[0.16em]">BIOFORGE AI</div>
            <div className="font-mono text-[9px] tracking-[0.14em] text-zinc-600">PRECISION STUDIO</div>
          </div>
        </div>

        <nav className="flex flex-1 flex-col gap-1 p-2">
          <NavLink
            to="/"
            className="flex items-center gap-3 rounded-lg border border-transparent px-3 py-2.5 text-xs text-muted transition-colors hover:bg-white/[0.04] hover:text-ink"
          >
            <Home className="h-4 w-4 shrink-0" />
            <span className={cn("hidden md:inline", collapsed && "md:hidden")}>Landing</span>
          </NavLink>
          <div className={cn("mb-1 mt-4 hidden px-3 font-mono text-[9px] uppercase tracking-[0.2em] text-zinc-600 md:block", collapsed && "md:hidden")}>
            Studio
          </div>
          {NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    "group flex items-center gap-3 rounded-lg border px-3 py-2.5 text-xs transition-colors",
                    isActive
                      ? "border-accent/20 bg-accent/10 text-ink"
                      : "border-transparent text-muted hover:bg-white/[0.04] hover:text-ink"
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className={cn("hidden truncate md:inline", collapsed && "md:hidden")}>{item.label}</span>
                <span className={cn("ml-auto hidden font-mono text-[9px] text-zinc-600 md:inline", collapsed && "md:hidden")}>{item.code}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-hairline p-2">
          <a
            href="https://github.com/shogun-support-99/bioforge-ai"
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-xs text-muted transition-colors hover:bg-white/[0.04] hover:text-ink"
          >
            <Github className="h-4 w-4 shrink-0" />
            <span className={cn("hidden md:inline", collapsed && "md:hidden")}>Source</span>
          </a>
          <button
            type="button"
            onClick={() => setCollapsed((value) => !value)}
            className="mt-1 flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-xs text-zinc-600 transition-colors hover:bg-white/[0.04] hover:text-ink"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4 shrink-0" /> : <PanelLeftClose className="h-4 w-4 shrink-0" />}
            <span className={cn("hidden md:inline", collapsed && "md:hidden")}>Collapse rail</span>
          </button>
        </div>
      </aside>

      <div className={cn("min-h-screen pl-16 transition-[padding] duration-300", collapsed ? "md:pl-16" : "md:pl-[220px]")}>
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-hairline bg-canvas/80 px-4 backdrop-blur-xl lg:px-6">
          <div className="flex min-w-0 items-center gap-2 font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-600">
            <span className="hidden sm:inline">Studio</span>
            <span className="hidden text-zinc-700 sm:inline">/</span>
            <span className="truncate text-muted">{current.label}</span>
          </div>

          <div className="ml-auto flex items-center gap-2">
            <button
              type="button"
              aria-label="BioAgent copilot"
              aria-expanded={agentOpen}
              onClick={() => setAgentOpen((value) => !value)}
              className="flex h-8 items-center gap-2 rounded-lg border border-accent/25 bg-accent/[0.07] px-3 text-[11px] text-accent transition-colors hover:bg-accent/10"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">BioAgent</span>
              <kbd className="hidden rounded border border-accent/20 bg-black/30 px-1.5 py-0.5 font-mono text-[9px] text-accent/80 sm:inline">
                ⌘J
              </kbd>
            </button>

            <button
              type="button"
              aria-label="Quick jump"
              onClick={() => setOpen(true)}
              className="flex h-8 items-center gap-2 rounded-lg border border-hairline bg-panel px-3 text-[11px] text-muted transition-colors hover:border-hairline-hover hover:text-ink"
            >
              <Search className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Quick jump</span>
              <kbd className="hidden rounded border border-hairline bg-black/30 px-1.5 py-0.5 font-mono text-[9px] text-zinc-500 sm:inline">
                Ctrl K
              </kbd>
            </button>

            <div className="hidden items-center gap-3 rounded-full border border-hairline bg-panel px-3 py-1.5 font-mono text-[10px] text-zinc-500 lg:flex">
              <span className="flex items-center gap-1.5">
                <span className={cn("h-1.5 w-1.5 rounded-full", health ? "bg-safe shadow-[0_0_8px_rgba(16,185,129,0.7)]" : "bg-zinc-600")} />
                {health ? health.free_models + " models" : "API offline"}
              </span>
              <span className="text-zinc-700">|</span>
              <span className="flex items-center gap-1">
                <Activity className="h-3 w-3" /> {health ? health.cpu_pct.toFixed(0) : "--"}%
              </span>
              <span className="flex items-center gap-1">
                <CommandIcon className="h-3 w-3" /> {health ? health.ram_used_gb.toFixed(1) : "--"} GB
              </span>
            </div>

            <Badge tone="accent" className="hidden xl:inline-flex">v3.0</Badge>
          </div>
        </header>

        <main className="p-4 lg:p-6">
          <Outlet />
        </main>
      </div>

      <Command.Dialog
        open={open}
        onOpenChange={setOpen}
        label="Command palette"
        className="fixed left-1/2 top-[16%] z-[100] w-[min(92vw,560px)] -translate-x-1/2 overflow-hidden rounded-xl border border-hairline bg-panel shadow-2xl"
      >
        <DialogPrimitive.Title className="sr-only">Command palette</DialogPrimitive.Title>
        <DialogPrimitive.Description className="sr-only">
          Jump to a studio module or load a preset.
        </DialogPrimitive.Description>
        <div className="flex items-center gap-2 border-b border-hairline px-4">
          <Search className="h-4 w-4 text-zinc-500" />
          <Command.Input
            placeholder="Jump to a module or load a preset..."
            className="h-12 w-full bg-transparent text-sm text-ink placeholder:text-zinc-600 focus:outline-none"
          />
          <kbd className="rounded border border-hairline bg-black/30 px-1.5 py-0.5 font-mono text-[9px] text-zinc-500">
            ESC
          </kbd>
        </div>
        <Command.List className="max-h-[340px] overflow-y-auto p-2">
          <Command.Empty className="px-3 py-8 text-center text-xs text-zinc-500">No matches.</Command.Empty>
          <Command.Group heading="Modules" className="px-1 py-1 text-[10px] uppercase tracking-[0.18em] text-zinc-600">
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
                  className="mt-1 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 text-xs text-muted data-[selected=true]:bg-white/[0.06] data-[selected=true]:text-ink"
                >
                  <Icon className="h-4 w-4" />
                  <span className="font-mono text-[9px] text-zinc-600">{item.code} //</span>
                  <span>{item.label}</span>
                </Command.Item>
              );
            })}
          </Command.Group>
          <Command.Separator className="my-1 h-px bg-hairline" />
          <Command.Group heading="Presets" className="px-1 py-1 text-[10px] uppercase tracking-[0.18em] text-zinc-600">
            {PRESETS.map((preset) => (
              <Command.Item
                key={preset.to}
                value={preset.label}
                onSelect={() => {
                  navigate(preset.to);
                  setOpen(false);
                }}
                className="mt-1 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 text-xs text-muted data-[selected=true]:bg-white/[0.06] data-[selected=true]:text-ink"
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
