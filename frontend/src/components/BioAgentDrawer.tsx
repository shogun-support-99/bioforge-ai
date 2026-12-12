import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
} from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  ArrowUp,
  BookOpen,
  Check,
  ChevronDown,
  Crosshair,
  Dna,
  ExternalLink,
  FlaskConical,
  Loader2,
  Pill,
  Sparkles,
  Wand2,
  X,
} from "lucide-react";
import {
  api,
  type AgentAction,
  type AgentChatResponse,
  type AgentCitation,
  type AgentOptimizeResponse,
  type AgentStep,
} from "@/lib/api";
import { useAgentContext } from "@/lib/agentContext";
import { cn, pct } from "@/lib/utils";

const DEFAULT_STARTERS = [
  "Compare BRAF WT vs V600E contacts for vemurafenib",
  "Score aspirin (CC(=O)Oc1ccccc1C(=O)O) and flag PAINS/Brenk alerts",
  "What FAERS signals exist for clopidogrel?",
];

const ROUTE_STARTERS: Record<string, string[]> = {
  "hit-to-lead": [
    "Score aspirin (CC(=O)Oc1ccccc1C(=O)O) and flag PAINS/Brenk alerts",
    "Look up EGFR in ChEMBL and summarize the IC50 landscape",
    "What FAERS signals exist for gefitinib?",
  ],
  "mutation-docking": [
    "Compare BRAF WT vs V600E contacts for vemurafenib",
    "Why is the Mpro Cys145 contact covalent?",
    "Find PubMed evidence on BRAF V600E resistance",
  ],
  "drug-safety": [
    "What FAERS signals exist for clopidogrel?",
    "What FAERS signals exist for warfarin?",
    "Find PubMed evidence on clopidogrel CYP2C19",
  ],
  "disease-triage": [
    "Find PubMed evidence on cardiovascular risk prediction",
    "Look up EGFR in ChEMBL and summarize the IC50 landscape",
    "What FAERS signals exist for metformin?",
  ],
};

const TOOL_ICONS: Record<string, typeof Sparkles> = {
  lookup_chembl: FlaskConical,
  score_molecule: Activity,
  search_pubmed: BookOpen,
  query_openfda: Pill,
  compare_mutation_preset: Crosshair,
};

type UserEntry = { id: string; role: "user"; content: string };
type AssistantEntry = { id: string; role: "assistant"; response: AgentChatResponse };
type Entry = UserEntry | AssistantEntry;

type Props = {
  open: boolean;
  onClose: () => void;
};

export function BioAgentDrawer({ open, onClose }: Props) {
  const location = useLocation();
  const navigate = useNavigate();
  const agentContext = useAgentContext();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [serverStarters, setServerStarters] = useState<string[] | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const counter = useRef(0);
  const requestId = useRef(0);
  const [optimize, setOptimize] = useState<AgentOptimizeResponse | null>(null);
  const [optimizing, setOptimizing] = useState(false);
  const [optimizeError, setOptimizeError] = useState<string | null>(null);

  const routeKey = location.pathname.split("/").filter(Boolean).pop() ?? "";
  const starters = serverStarters ?? ROUTE_STARTERS[routeKey] ?? DEFAULT_STARTERS;

  useEffect(() => {
    if (!open) return;
    const timer = window.setTimeout(() => inputRef.current?.focus(), 140);
    return () => window.clearTimeout(timer);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  useEffect(() => {
    const node = scrollRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [entries, busy]);

  async function send(raw: string) {
    const message = raw.trim();
    if (!message || busy) return;
    if (message.length > 800) {
      setError("Keep the question under 800 characters.");
      return;
    }
    const prior = entries;
    const history = prior
      .slice(-6)
      .map((entry) =>
        entry.role === "user"
          ? { role: "user" as const, content: entry.content }
          : { role: "assistant" as const, content: entry.response.answer }
      );
    const userEntry: UserEntry = {
      id: "u" + String(++counter.current),
      role: "user",
      content: message,
    };
    const currentRequest = ++requestId.current;
    setEntries([...prior, userEntry]);
    setInput("");
    setBusy(true);
    setError(null);
    try {
      const response = await api.agentChat({
        message,
        history,
        messages: [...history, { role: "user" as const, content: message }],
        route: location.pathname,
        context: { ...agentContext, route: location.pathname },
      });
      if (requestId.current !== currentRequest) return;
      setEntries([
        ...prior,
        userEntry,
        {
          id: "a" + String(++counter.current),
          role: "assistant",
          response,
        },
      ]);
      if (response.suggestions.length) setServerStarters(response.suggestions);
    } catch (exc) {
      if (requestId.current !== currentRequest) return;
      setError(
        exc instanceof Error
          ? exc.message
          : "BioAgent could not complete this request."
      );
    } finally {
      if (requestId.current === currentRequest) setBusy(false);
    }
  }

  async function runOptimize() {
    if (!agentContext.active_smiles || optimizing) return;
    setOptimizing(true);
    setOptimizeError(null);
    try {
      const response = await api.agentOptimize({
        smiles: agentContext.active_smiles,
        name: agentContext.active_name,
        metrics: agentContext.active_metrics,
        context: { ...agentContext, route: location.pathname },
      });
      setOptimize(response);
    } catch (exc) {
      setOptimizeError(
        exc instanceof Error ? exc.message : "Auto-optimization could not complete."
      );
    } finally {
      setOptimizing(false);
    }
  }

  function applyOptimization(smiles: string, name: string) {
    navigate(
      "/studio/hit-to-lead?smiles=" + encodeURIComponent(smiles) + "&name=" + encodeURIComponent(name)
    );
    setOptimize(null);
    onClose();
  }

  function handleAction(action: AgentAction) {
    const params = new URLSearchParams();
    if (action.kind === "smiles" && action.smiles) {
      params.set("smiles", action.smiles);
      if (action.name) params.set("name", action.name);
    } else if (action.kind === "drugs" && action.drugs?.length) {
      params.set("drugs", action.drugs.join(","));
    } else if (action.kind === "target" && action.target) {
      params.set("preset", action.target);
    }
    const query = params.toString();
    navigate(action.route + (query ? "?" + query : ""));
    onClose();
  }

  function reset() {
    requestId.current += 1;
    setEntries([]);
    setError(null);
    setBusy(false);
    setServerStarters(null);
  }

  function onComposerKey(event: ReactKeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void send(input);
    }
  }

  return (
    <aside
      role="dialog"
      aria-label="BioAgent panel"
      aria-hidden={!open}
      {...(!open ? { inert: "" } : {})}
      className={cn(
        "fixed bottom-0 right-0 top-0 z-50 flex w-full flex-col border-l border-hairline bg-panel shadow-2xl transition-transform duration-300 sm:bottom-3 sm:right-3 sm:top-3 sm:w-[440px] sm:rounded-xl sm:border",
        open ? "translate-x-0" : "pointer-events-none translate-x-full"
      )}
    >
      <header className="flex h-14 shrink-0 items-center gap-2.5 border-b border-hairline px-4">
        <span className="grid h-8 w-8 place-items-center rounded-md border border-accent/30 bg-accent/10">
          <Sparkles className="h-4 w-4 text-accent-strong" />
        </span>
        <div className="min-w-0">
          <div className="text-sm font-semibold tracking-tight">BioAgent</div>
          <div className="text-[10px] font-medium text-muted">
            4-step tool loop · cited answers
          </div>
        </div>
        <div className="ml-auto flex items-center gap-1.5">
          {entries.length > 0 && (
            <button
              type="button"
              onClick={reset}
              disabled={busy}
              className="rounded-md px-2 py-1 text-[10px] font-semibold text-muted transition-colors hover:bg-elevated hover:text-ink disabled:opacity-40"
            >
              Reset
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            aria-label="Close BioAgent"
            className="grid h-8 w-8 place-items-center rounded-md border border-hairline bg-canvas/50 text-muted transition-colors hover:text-ink"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </header>

      <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-4" tabIndex={0} role="region" aria-label="BioAgent conversation">
        {agentContext.active_smiles && (
          <div className="mb-4 rounded-xl border border-accent/25 bg-accent/[0.05] p-3.5">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="eyebrow flex items-center gap-1.5">
                  <Wand2 className="h-3 w-3 text-accent-strong" /> Lead optimization
                </div>
                <div className="mt-1 truncate text-xs font-medium text-ink">
                  {agentContext.active_name ?? "Active lead"}
                </div>
                <div className="mt-0.5 truncate font-mono text-[9px] text-muted" title={agentContext.active_smiles}>
                  {agentContext.active_smiles}
                </div>
              </div>
              <button
                type="button"
                data-testid="auto-optimize"
                onClick={() => void runOptimize()}
                disabled={optimizing}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-md bg-accent px-2.5 py-1.5 text-[11px] font-semibold text-accent-foreground transition-colors hover:bg-accent/90 disabled:opacity-60"
              >
                {optimizing ? <Loader2 className="h-3 w-3 animate-spin" /> : <Wand2 className="h-3 w-3" />}
                {optimizing ? "Verifying..." : "Auto-Optimize Active Lead"}
              </button>
            </div>
            {optimizeError && (
              <div className="mt-2 rounded-md border border-alert/30 bg-alert/10 px-2 py-1.5 text-[10px] leading-4 text-alert">
                {optimizeError}
              </div>
            )}
            {optimize && (
              <OptimizationCards response={optimize} onApply={applyOptimization} />
            )}
          </div>
        )}

        {entries.length === 0 && !busy ? (
          <div className="space-y-4">
            <div className="rounded-xl border border-hairline bg-canvas/50 p-4">
              <div className="eyebrow flex items-center gap-2">
                <Sparkles className="h-3 w-3 text-accent-strong" /> Multi-tool copilot
              </div>
              <p className="mt-2 text-xs leading-5 text-muted">
                Ask about a target, molecule, paper or FAERS signal. BioAgent plans at
                most four read-only tool calls, then answers with inline citations.
              </p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {["ChEMBL", "RDKit", "PubMed", "OpenFDA", "Presets"].map((label) => (
                  <span
                    key={label}
                    className="rounded border border-hairline bg-elevated px-1.5 py-0.5 text-[9px] font-medium text-muted"
                  >
                    {label}
                  </span>
                ))}
              </div>
            </div>
            <div>
              <div className="eyebrow mb-2">Starter prompts</div>
              <div className="grid gap-2">
                {starters.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void send(prompt)}
                    className="group flex items-start gap-2 rounded-lg border border-hairline bg-panel px-3 py-2.5 text-left text-[11px] leading-5 text-muted transition-colors hover:border-accent/30 hover:bg-accent/[0.04] hover:text-ink"
                  >
                    <Sparkles className="mt-0.5 h-3 w-3 shrink-0 text-accent-strong" />
                    <span>{prompt}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {entries.map((entry) =>
              entry.role === "user" ? (
                <div key={entry.id} className="flex justify-end">
                  <div className="max-w-[88%] rounded-xl rounded-br-sm border border-accent/25 bg-accent/10 px-3 py-2 text-xs leading-5 text-ink">
                    {entry.content}
                  </div>
                </div>
              ) : (
                <AssistantBlock
                  key={entry.id}
                  response={entry.response}
                  onAction={handleAction}
                />
              )
            )}
            {busy && (
              <div className="flex items-center gap-2 rounded-lg border border-hairline bg-canvas/50 px-3 py-2.5">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-accent-strong" />
                <span className="text-[10px] font-medium text-muted">
                  Planning · executing tools · synthesizing
                </span>
              </div>
            )}
            {error && (
              <div className="flex items-start gap-2 rounded-lg border border-alert/30 bg-alert/10 px-3 py-2 text-[10px] leading-5 text-alert">
                <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                <span>{error}</span>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="shrink-0 border-t border-hairline bg-panel/95 p-3">
        <div className="rounded-xl border border-hairline bg-canvas/80 transition-colors focus-within:border-accent/40">
          <textarea
            aria-label="Message BioAgent"
            ref={inputRef}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={onComposerKey}
            rows={2}
            maxLength={800}
            placeholder="Ask about a target, molecule, paper or FAERS signal..."
            className="w-full resize-none bg-transparent px-3 pt-2.5 text-xs leading-5 text-ink placeholder:text-muted focus:outline-none"
          />
          <div className="flex items-center justify-between px-2.5 pb-2">
            <span className="text-[9px] text-muted">
              Enter send · Shift+Enter newline · ⌘J toggle
            </span>
            <button
              type="button"
              onClick={() => void send(input)}
              disabled={!input.trim() || busy}
              aria-label="Send to BioAgent"
              className="grid h-7 w-7 place-items-center rounded-md bg-accent text-accent-foreground transition-colors hover:bg-accent/90 disabled:bg-elevated disabled:text-muted"
            >
              {busy ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <ArrowUp className="h-3.5 w-3.5" />
              )}
            </button>
          </div>
        </div>
        <p className="mt-1.5 text-center text-[9px] text-muted">
          Research demo · cached public data · not medical advice
        </p>
      </div>
    </aside>
  );
}

function AssistantBlock({
  response,
  onAction,
}: {
  response: AgentChatResponse;
  onAction: (action: AgentAction) => void;
}) {
  return (
    <div className="space-y-2">
      <TracePanel steps={response.steps} citations={response.citations} />
      <div className="rounded-xl border border-hairline bg-canvas/50 p-3">
        <MarkdownAnswer text={response.answer} citations={response.citations} />
        {response.citations.length > 0 && (
          <div className="mt-3 border-t border-hairline pt-2">
            <div className="eyebrow mb-1.5">Sources</div>
            <div className="flex flex-wrap gap-1">
              {response.citations.map((citation) => (
                <CitationChip
                  key={citation.id}
                  id={citation.id}
                  citations={response.citations}
                  withLabel
                />
              ))}
            </div>
          </div>
        )}
        {response.actions?.length > 0 && (
          <div className="mt-3 border-t border-hairline pt-2">
            <div className="eyebrow mb-1.5">Next step</div>
            <div className="flex flex-wrap gap-1.5">
              {response.actions.map((action) => (
                <button
                  key={action.label}
                  type="button"
                  onClick={() => onAction(action)}
                  className="inline-flex items-center gap-1 rounded-md border border-accent/30 bg-accent/10 px-2 py-1 text-[10px] text-ink transition-colors hover:bg-accent/20"
                >
                  <ArrowRight className="h-3 w-3 text-accent-strong" />
                  {action.label}
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-hairline pt-2 font-mono text-[8px] text-muted">
          <span>
            {response.llm
              ? (response.llm.provider_label || response.llm.model || "Free LLM") +
                " · " +
                response.llm.latency_ms +
                " ms"
              : "Local deterministic synthesis"}
          </span>
          <span>
            {response.planner === "llm" ? "LLM-routed" : "Rule-routed"} ·{" "}
            {response.steps.length}/{response.max_steps} tools · {response.elapsed_ms} ms
          </span>
        </div>
      </div>
    </div>
  );
}

function TracePanel({
  steps,
  citations,
}: {
  steps: AgentStep[];
  citations: AgentCitation[];
}) {
  const [open, setOpen] = useState(false);
  if (!steps.length) return null;
  return (
    <div className="overflow-hidden rounded-lg border border-hairline bg-panel/80">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left transition-colors hover:bg-white/[0.03]"
      >
        <span
          className={cn(
            "h-1.5 w-1.5 rounded-full",
            steps.every((step) => step.ok) ? "bg-safe" : "bg-amber"
          )}
        />
        <span className="text-[10px] font-medium text-muted">
          Tool trace · {steps.length} {steps.length === 1 ? "step" : "steps"}
        </span>
        <span className="ml-auto flex items-center gap-1">
          {steps.map((step) => {
            const Icon = TOOL_ICONS[step.tool] ?? Sparkles;
            return <Icon key={step.index} className="h-3 w-3 text-accent-strong" />;
          })}
        </span>
        <ChevronDown
          className={cn(
            "h-3 w-3 text-muted transition-transform",
            open && "rotate-180"
          )}
        />
      </button>
      {open && (
        <div className="space-y-1 border-t border-hairline p-1.5">
          {steps.map((step) => (
            <StepPill key={step.index} step={step} citations={citations} />
          ))}
        </div>
      )}
    </div>
  );
}

function StepPill({
  step,
  citations,
}: {
  step: AgentStep;
  citations: AgentCitation[];
}) {
  const [open, setOpen] = useState(false);
  const Icon = TOOL_ICONS[step.tool] ?? Sparkles;
  const args = Object.entries(step.args)
    .map(([key, value]) => key + "=" + String(value))
    .join(" · ");
  return (
    <div className="overflow-hidden rounded-md border border-hairline bg-canvas/50">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center gap-2 px-2 py-1.5 text-left transition-colors hover:bg-white/[0.03]"
      >
        <Icon className="h-3 w-3 text-accent-strong" />
        <span className="text-[10px] text-ink">{step.label}</span>
        <span className="text-[9px] text-muted">{step.latency_ms} ms</span>
        {step.ok ? (
          <Check className="h-3 w-3 text-safe" />
        ) : (
          <AlertTriangle className="h-3 w-3 text-alert" />
        )}
        <ChevronDown
          className={cn(
            "ml-auto h-2.5 w-2.5 text-muted transition-transform",
            open && "rotate-180"
          )}
        />
      </button>
      {open && (
        <div className="border-t border-hairline px-2 py-1.5">
          {args && (
            <div className="break-all font-mono text-[8px] leading-4 text-muted">
              {args}
            </div>
          )}
          <div className="mt-1 text-[10px] leading-4 text-zinc-300">
            {step.summary}
          </div>
          {step.citation_ids.length > 0 && (
            <div className="mt-1 flex flex-wrap gap-1">
              {step.citation_ids.map((id) => (
                <CitationChip key={id} id={id} citations={citations} />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function CitationChip({
  id,
  citations,
  withLabel = false,
}: {
  id: string;
  citations: AgentCitation[];
  withLabel?: boolean;
}) {
  const citation = citations.find((item) => item.id === id);
  if (!citation) {
    return (
      <span className="text-[9px] text-muted">[{id}]</span>
    );
  }
  return (
    <a
      href={citation.url}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-1 rounded border border-accent/20 bg-accent/[0.06] px-1.5 py-0.5 font-mono text-[8px] text-accent-strong transition-colors hover:bg-accent/10"
    >
      <span>{id}</span>
      {withLabel && <span className="max-w-[180px] truncate">{citation.label}</span>}
      <ExternalLink className="h-2 w-2 shrink-0" />
    </a>
  );
}

function MarkdownAnswer({
  text,
  citations,
}: {
  text: string;
  citations: AgentCitation[];
}) {
  const map = useMemo(() => {
    const rows = new Map<string, AgentCitation>();
    citations.forEach((citation) => rows.set(citation.id, citation));
    return rows;
  }, [citations]);

  const blocks: ReactNode[] = [];
  let bullets: string[] = [];
  let ordered: string[] = [];

  const flush = () => {
    if (bullets.length) {
      const items = bullets;
      bullets = [];
      blocks.push(
        <ul key={"ul-" + String(blocks.length)} className="my-1 space-y-0.5 pl-3">
          {items.map((item, index) => (
            <li
              key={index}
              className="flex gap-1.5 text-[11px] leading-5 text-zinc-300"
            >
              <span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-accent/60" />
              <span>{inline(item, map)}</span>
            </li>
          ))}
        </ul>
      );
    }
    if (ordered.length) {
      const items = ordered;
      ordered = [];
      blocks.push(
        <ol
          key={"ol-" + String(blocks.length)}
          className="my-1 list-decimal space-y-0.5 pl-5 text-[11px] leading-5 text-zinc-300"
        >
          {items.map((item, index) => (
            <li key={index}>{inline(item, map)}</li>
          ))}
        </ol>
      );
    }
  };

  text.split(/\r?\n/).forEach((raw) => {
    const line = raw.trim();
    if (!line.trim()) {
      flush();
      return;
    }
    if (line.startsWith("### ")) {
      flush();
      blocks.push(
        <h4
          key={"h4-" + String(blocks.length)}
          className="mt-2 text-xs font-semibold tracking-tight text-ink"
        >
          {inline(line.slice(4), map)}
        </h4>
      );
      return;
    }
    if (line.startsWith("## ")) {
      flush();
      blocks.push(
        <h3
          key={"h3-" + String(blocks.length)}
          className="mt-2 text-sm font-semibold tracking-tight text-ink"
        >
          {inline(line.slice(3), map)}
        </h3>
      );
      return;
    }
    if (line.startsWith("# ")) {
      flush();
      blocks.push(
        <h2
          key={"h2-" + String(blocks.length)}
          className="mt-2 text-sm font-semibold tracking-tight text-ink"
        >
          {inline(line.slice(2), map)}
        </h2>
      );
      return;
    }
    if (line.startsWith("- ") || line.startsWith("* ")) {
      if (ordered.length) flush();
      bullets.push(line.slice(2));
      return;
    }
    const numbered = line.match(/^(\d+)\.\s+(.*)$/);
    if (numbered) {
      if (bullets.length) flush();
      ordered.push(numbered[2]);
      return;
    }
    flush();
    blocks.push(
      <p
        key={"p-" + String(blocks.length)}
        className="text-[11px] leading-5 text-zinc-300"
      >
        {inline(line, map)}
      </p>
    );
  });
  flush();

  return <div className="space-y-1">{blocks}</div>;
}

function inline(
  text: string,
  citations: Map<string, AgentCitation>
): ReactNode[] {
  const normalized = text.replace(/\\([_*\[\]()#+\-.!])/g, "$1");
  const tokens = normalized.split(
    /(\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\)|\[C\d+(?:\s*,\s*C\d+)*\])/g
  );
  return tokens.map((token, index) => {
    if (!token) return null;
    if (token.startsWith("**") && token.endsWith("**") && token.length > 4) {
      return (
        <strong key={index} className="font-semibold text-ink">
          {token.slice(2, -2)}
        </strong>
      );
    }
    if (/^\[C\d+(?:\s*,\s*C\d+)*\]$/.test(token)) {
      const ids = token
        .slice(1, -1)
        .split(",")
        .map((value) => value.trim());
      return (
        <span key={index} className="inline-flex gap-0.5 align-baseline">
          {ids.map((id) => {
            const citation = citations.get(id);
            if (!citation) {
              return (
                <span key={id} className="font-mono text-[8px] text-muted">
                  [{id}]
                </span>
              );
            }
            return (
              <a
                key={id}
                href={citation.url}
                target="_blank"
                rel="noreferrer"
                className="mx-0.5 inline-flex translate-y-[-1px] items-center rounded border border-accent/25 bg-accent/10 px-1 py-px font-mono text-[8px] text-accent-strong transition-colors hover:bg-accent/20"
              >
                {id}
              </a>
            );
          })}
        </span>
      );
    }
    const link = token.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
    if (link) {
      return (
        <a
          key={index}
          href={link[2]}
          target="_blank"
          rel="noreferrer"
          className="text-accent-strong underline decoration-accent/30 underline-offset-2 hover:decoration-accent"
        >
          {link[1]}
        </a>
      );
    }
    return <span key={index}>{token}</span>;
  });
}

function signed(value: number, digits = 2): string {
  return (value >= 0 ? "+" : "") + value.toFixed(digits);
}

function DeltaBadge({
  label,
  value,
  digits,
  higherIsBetter,
  unit,
}: {
  label: string;
  value: number;
  digits: number;
  higherIsBetter: boolean;
  unit?: string;
}) {
  const good = higherIsBetter ? value > 0 : value < 0;
  const bad = higherIsBetter ? value < 0 : value > 0;
  return (
    <div
      className={cn(
        "rounded-md border px-1.5 py-1",
        good
          ? "border-safe/30 bg-safe/10 text-safe"
          : bad
            ? "border-alert/30 bg-alert/10 text-alert"
            : "border-hairline bg-canvas/40 text-muted"
      )}
    >
      <div className="font-mono text-[7px] uppercase tracking-[0.1em]">{label}</div>
      <div className="font-mono text-[10px] font-semibold">
        {signed(value, digits)}
        {unit ? <span className="ml-0.5 text-[8px] font-normal">{unit}</span> : null}
      </div>
    </div>
  );
}

function OptimizationCards({
  response,
  onApply,
}: {
  response: AgentOptimizeResponse;
  onApply: (smiles: string, name: string) => void;
}) {
  return (
    <div data-testid="optimize-cards" className="mt-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-1 font-mono text-[8px] uppercase tracking-[0.1em] text-muted">
        <span>
          {response.candidates.length} verified edits ·{" "}
          {response.fallback ? "RDKit fallback" : "LLM proposal"}
        </span>
        <span>{response.elapsed_ms} ms</span>
      </div>
      {response.candidates.map((row) => (
        <div
          key={row.smiles}
          data-testid="optimize-card"
          className="rounded-lg border border-hairline bg-panel p-2.5"
        >
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <span className="font-mono text-[9px] font-semibold text-accent-strong">{row.name}</span>
                <span className="truncate text-[10px] font-medium text-ink">{row.transform}</span>
              </div>
              <div className="mt-0.5 break-all font-mono text-[8px] leading-4 text-muted" title={row.smiles}>
                {row.smiles}
              </div>
            </div>
            <span className="shrink-0 rounded border border-hairline bg-canvas/50 px-1.5 py-0.5 font-mono text-[7px] uppercase tracking-[0.1em] text-muted">
              {row.source === "llm" ? "LLM" : "RDKit"}
            </span>
          </div>
          <p className="mt-1.5 text-[10px] leading-4 text-muted">{row.rationale}</p>
          <div className="mt-2 grid grid-cols-3 gap-1.5">
            <DeltaBadge label="ΔQED" value={row.delta.qed} digits={3} higherIsBetter />
            <DeltaBadge
              label="ΔhERG"
              value={row.delta.herg * 100}
              digits={1}
              higherIsBetter={false}
              unit="pp"
            />
            <DeltaBadge label="ΔSA" value={row.delta.sa_score} digits={2} higherIsBetter={false} />
          </div>
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-1 font-mono text-[8px] text-muted">
            <span>
              QED {row.qed.toFixed(3)} · SA {row.sa_score == null ? "--" : row.sa_score.toFixed(2)}
            </span>
            <span>
              hERG {pct(row.herg, 1)} · PAINS {row.pains_count} · Tox21 {pct(row.tox21, 1)}
            </span>
          </div>
          <button
            type="button"
            data-testid="apply-optimize"
            onClick={() => onApply(row.smiles, row.name + " · " + row.transform)}
            className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-md border border-accent/30 bg-accent/10 px-2 py-1.5 text-[10px] font-medium text-ink transition-colors hover:bg-accent/20"
          >
            <ArrowRight className="h-3 w-3 text-accent-strong" /> Apply to Workbench
          </button>
        </div>
      ))}
      <p className="font-mono text-[8px] leading-4 text-muted">{response.disclaimer}</p>
    </div>
  );
}
