import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { Atom, Dna, Download, Loader2, Play, Sparkles } from "lucide-react";
import {
  api,
  type Rfd4Design,
  type Rfd4PresetsResponse,
  type Rfd4Task,
} from "@/lib/api";
import { cleanMetrics, usePublishAgentContext } from "@/lib/agentContext";
import { cn, fixed } from "@/lib/utils";
import { DevelopabilityCards, type ProtParamProfile } from "@/components/DevelopabilityCards";
import { DossierExport } from "@/components/DossierExport";
import { MolViewer3D } from "@/components/MolViewer3D";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

type TaskId = Rfd4Task["id"];

function downloadCif(design: Rfd4Design) {
  const blob = new Blob([design.mmcif_data], { type: "chemical/x-mmcif" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "bioforge-rfd4-" + design.task + "-" + design.residue_count + "aa.cif";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 4000);
}

function Metric({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="rounded-lg border border-hairline bg-canvas/60 px-3 py-2.5">
      <div className="eyebrow">{label}</div>
      <div className="mt-1 text-xl font-semibold mono-num text-ink">{value}</div>
      <div className="mt-0.5 font-mono text-[8px] text-muted">{note}</div>
    </div>
  );
}

export function Rfd4DesignPanel() {
  const location = useLocation();
  const [bundle, setBundle] = useState<Rfd4PresetsResponse | null>(null);
  const [task, setTask] = useState<TaskId>("monomer");
  const [length, setLength] = useState(60);
  const [steps, setSteps] = useState(20);
  const [result, setResult] = useState<Rfd4Design | null>(null);
  const [loadingPresets, setLoadingPresets] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestSeq = useRef(0);

  useEffect(() => {
    let alive = true;
    setLoadingPresets(true);
    api.rfd4Presets()
      .then((data) => {
        if (!alive) return;
        setBundle(data);
        setResult(data.designs.monomer ?? null);
      })
      .catch((exc) => {
        if (alive) setError(exc instanceof Error ? exc.message : "Unable to load RFD4 presets.");
      })
      .finally(() => {
        if (alive) setLoadingPresets(false);
      });
    return () => {
      alive = false;
      requestSeq.current += 1;
    };
  }, []);

  const taskMeta = useMemo(
    () => bundle?.tasks.find((item) => item.id === task) ?? null,
    [bundle, task]
  );

  usePublishAgentContext(
    {
      route: location.pathname,
      active_name: result ? "RFD4-Proteina · " + result.task_label : "RFD4-Proteina design",
      active_target: result?.target ?? "de novo protein",
      active_metrics: cleanMetrics({
        residue_count: result?.residue_count,
        diffusion_steps: result?.diffusion_steps,
        clash_fraction: result?.clash_fraction,
        bond_violations: result?.bond_violations,
      }),
    },
    [location.pathname, result]
  );

  function applyPreset(id: TaskId) {
    const meta = bundle?.tasks.find((item) => item.id === id);
    setTask(id);
    setLength(meta?.default_length ?? 60);
    setSteps(meta?.default_steps ?? 20);
    setResult(bundle?.designs[id] ?? null);
    setError(null);
  }

  async function generate() {
    const seq = ++requestSeq.current;
    setGenerating(true);
    setError(null);
    try {
      const design = await api.rfd4Design({ task, length, diffusion_steps: steps });
      if (seq === requestSeq.current) setResult(design);
    } catch (exc) {
      if (seq === requestSeq.current) {
        setError(exc instanceof Error ? exc.message : "RFD4 design failed.");
      }
    } finally {
      if (seq === requestSeq.current) setGenerating(false);
    }
  }

  const sequence = result?.sequence.match(/.{1,10}/g)?.join(" ") ?? "";

  return (
    <section className="space-y-4" aria-label="De Novo Design RFD4-Proteina">
      <div className="bento-shell p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="eyebrow flex items-center gap-2">
              <Dna className="h-3 w-3 text-accent-strong" /> Generative protein design
            </div>
            <h2 className="mt-1 text-base font-semibold tracking-tight">De Novo Design · RFD4-Proteina</h2>
            <p className="mt-1 max-w-2xl text-[11px] leading-5 text-muted">
              Hosted NVIDIA generation with a 75-second timeout and 24-hour SHA-1 cache. If the trial
              endpoint is unavailable, the source badge switches to a real cached NIM reference.
            </p>
          </div>
          <Badge tone="accent">
            <Atom className="h-3 w-3" /> mmCIF · sequence · structural QC
          </Badge>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-hairline pt-3">
          <span className="eyebrow mr-1">1-click presets</span>
          {(bundle?.tasks ?? []).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => applyPreset(item.id)}
              className={cn(
                "rounded-full border px-2.5 py-1 font-mono text-[9px] uppercase tracking-[0.08em] transition-colors",
                task === item.id
                  ? "border-accent/40 bg-accent/10 text-accent-strong"
                  : "border-hairline bg-canvas/60 text-muted hover:text-ink"
              )}
            >
              {item.label} · {item.default_length} aa / {item.default_steps} steps
            </button>
          ))}
          {loadingPresets && <Loader2 className="h-3.5 w-3.5 animate-spin text-muted" />}
        </div>

        <div className="mt-4 grid gap-3 md:grid-cols-[minmax(180px,1.4fr)_1fr_1fr_auto] md:items-end">
          <label className="block">
            <span className="eyebrow">Task</span>
            <select
              aria-label="RFD4 task"
              value={task}
              onChange={(event) => applyPreset(event.target.value as TaskId)}
              className="mt-1.5 h-9 w-full rounded-md border border-hairline bg-canvas px-2.5 text-xs text-ink outline-none transition-colors focus:border-accent/50"
            >
              {(bundle?.tasks ?? []).map((item) => (
                <option key={item.id} value={item.id}>{item.label}</option>
              ))}
              {!bundle && <option value="monomer">De Novo Monomer</option>}
            </select>
          </label>
          <label className="block">
            <span className="eyebrow">Length · amino acids</span>
            <Input
              aria-label="Design length"
              type="number"
              min={taskMeta?.min_length ?? 30}
              max={taskMeta?.max_length ?? 160}
              value={length}
              onChange={(event) => {
                const next = Number(event.target.value);
                if (Number.isFinite(next)) setLength(Math.round(next));
              }}
              className="mt-1.5"
            />
          </label>
          <label className="block">
            <span className="eyebrow">Diffusion steps</span>
            <Input
              aria-label="Diffusion steps"
              type="number"
              min={10}
              max={100}
              value={steps}
              onChange={(event) => {
                const next = Number(event.target.value);
                if (Number.isFinite(next)) setSteps(Math.round(next));
              }}
              className="mt-1.5"
            />
          </label>
          <Button onClick={generate} disabled={generating || loadingPresets || !bundle}>
            {generating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {generating ? "Generating..." : "Generate Design"}
          </Button>
        </div>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 font-mono text-[8.5px] text-muted">
          <span>{taskMeta?.description ?? "Loading verified RFD4 task schema..."}</span>
          <span>thinking_low · 1 replicate · batch size 1</span>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-alert/30 bg-alert/10 px-4 py-3 text-xs text-alert" role="alert">
          {error}
        </div>
      )}

      {result ? (
        <>
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.4fr)_minmax(320px,0.8fr)]">
            <MolViewer3D
              pdb={result.mmcif_data}
              structureFormat="mmcif"
              colorMode="chain"
              height={460}
              title={"RFD4-Proteina · " + result.task_label}
              meta={result.source}
              insight={{
                title: "RFD4-Proteina // designed structure",
                body: result.target
                  ? "Chain A is the designed miniprotein; the held " + result.target + " target is retained in the same mmCIF complex."
                  : "A single designed chain decoded from the RFD4-Proteina latent diffusion trajectory.",
                badge: result.residue_count + " designed residues",
              }}
            />
            <div className="space-y-3">
              <div className="bento-shell p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="eyebrow">Provenance</div>
                  <Badge tone={result.is_live ? "safe" : "amber"}>{result.source}</Badge>
                </div>
                <div className="mt-3 flex items-center justify-between gap-2 border-t border-hairline pt-3">
                  <div>
                    <div className="text-sm font-semibold text-ink">{result.task_label}</div>
                    <div className="mt-0.5 font-mono text-[9px] text-muted">
                      {result.model} · request {result.request_id ?? "cached-reference"}
                    </div>
                  </div>
                  <Button variant="secondary" size="sm" onClick={() => downloadCif(result)}>
                    <Download className="h-3.5 w-3.5" /> Download .CIF
                  </Button>
                </div>
                {result.notice && (
                  <p className="mt-3 rounded-md border border-amber/25 bg-amber/[0.06] px-2.5 py-2 text-[10px] leading-4 text-amber">
                    {result.notice}
                  </p>
                )}
              </div>

              <div className="grid grid-cols-2 gap-2">
                <Metric label="Residues" value={String(result.residue_count)} note={result.structure_residue_count ? result.structure_residue_count + " in full complex" : "designed chain"} />
                <Metric label="Diffusion" value={String(result.diffusion_steps)} note="integration steps" />
                <Metric label="Clash fraction" value={fixed(result.clash_fraction * 100, 2) + "%"} note="inter-residue < 1.5 Å" />
                <Metric label="Bond violations" value={fixed(result.bond_violations * 100, 2) + "%"} note="unreasonable bond lengths" />
              </div>

              <DevelopabilityCards
                profile={(result.protparam ?? null) as ProtParamProfile | null}
                title="RFD4 developability · ProtParam"
              />

              <DossierExport
                lab="mutation-docking"
                formats={["pdf"]}
                title={"RFD4 developability dossier / " + result.task_label}
                className="w-full [&>button]:w-full"
                context={{
                  label: "RFD4 · " + result.task_label,
                  pdb_id: "de novo",
                  protein: "RFD4-Proteina designed chain",
                  mutation: "WT",
                  ligand: "none",
                  method: result.source + " · " + result.model,
                  contacts: [],
                  summary: { total: 0 },
                  thresholds: {},
                  protparam: result.protparam ?? null,
                  notes: result.notice,
                }}
              />
            </div>
          </div>

          <div className="bento-shell p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="eyebrow flex items-center gap-2">
                <Sparkles className="h-3 w-3 text-accent-strong" /> Designed amino-acid sequence
              </div>
              <span className="font-mono text-[9px] text-muted">{result.sequence.length} aa · one-letter code</span>
            </div>
            <p tabIndex={0} className="mt-3 max-h-36 overflow-auto whitespace-pre-wrap break-all rounded-lg border border-hairline bg-canvas/60 p-3 font-mono text-[11px] leading-6 tracking-[0.08em] text-ink">
              {sequence}
            </p>
            {result.warnings.length > 0 && (
              <details className="mt-3 rounded-md border border-hairline bg-canvas/40 px-3 py-2 text-[10px] text-muted">
                <summary className="cursor-pointer font-mono text-[9px] uppercase tracking-[0.1em]">NIM sampling note</summary>
                <p className="mt-2 leading-5">{result.warnings[0]}</p>
              </details>
            )}
          </div>
        </>
      ) : !loadingPresets && !error ? (
        <div className="grid min-h-[260px] place-items-center rounded-xl border border-dashed border-hairline text-xs text-muted">
          Choose a task and generate a design.
        </div>
      ) : null}
    </section>
  );
}
