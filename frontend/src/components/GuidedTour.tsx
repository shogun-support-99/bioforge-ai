import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Compass, X } from "lucide-react";
import { cn } from "@/lib/utils";

const STEPS = [
  {
    route: "/studio/hit-to-lead",
    tag: "01 / Hit-to-Lead",
    title: "Edit a scaffold",
    body: "Inspect Gefitinib, read the closest FDA drug by Morgan Tanimoto, and pin a lead to the Bench.",
  },
  {
    route: "/studio/mutation-docking?mode=rfd4",
    tag: "03 / Mutation 3D",
    title: "Inspect 3D H-bonds & RFD4-Proteina",
    body: "Open the 3D viewer, generate a de novo design, and check MW, pI and instability telemetry.",
  },
  {
    route: "/studio/disease-triage?preset=high",
    tag: "02 / Disease Triage",
    title: "Simulate a clinical intervention",
    body: "Lock the high-risk baseline and toggle BP, LDL or BMI to see exact risk deltas.",
  },
  {
    route: "/studio/drug-safety?drug=Gefitinib",
    tag: "04 / Drug Safety",
    title: "Check OpenFDA FAERS & CYP450",
    body: "Read FAERS signals, CYP450 conflicts, CPIC alerts, and a cited safety briefing.",
  },
];

export function GuidedTour({ variant = "studio" }: { variant?: "studio" | "landing" }) {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [index, setIndex] = useState(0);
  const step = STEPS[index];

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  function start() {
    setIndex(0);
    setOpen(true);
    navigate(STEPS[0].route);
  }

  function next() {
    if (index >= STEPS.length - 1) {
      setOpen(false);
      return;
    }
    const nextIndex = index + 1;
    setIndex(nextIndex);
    navigate(STEPS[nextIndex].route);
  }

  function back() {
    if (index === 0) return;
    const previous = index - 1;
    setIndex(previous);
    navigate(STEPS[previous].route);
  }

  return (
    <>
      <button
        type="button"
        data-testid="quick-tour"
        onClick={start}
        title="30-second guided tour"
        className={cn(
          "inline-flex h-9 items-center gap-1.5 rounded-full border border-hairline bg-panel/70 px-3 text-[10px] font-medium text-muted transition-colors hover:border-accent/40 hover:text-accent",
          variant === "landing" && "h-9 px-3.5 text-[11px]"
        )}
      >
        <Compass className="h-3.5 w-3.5" />
        Quick Tour
      </button>

      {open && (
        <div
          data-testid="guided-tour"
          role="dialog"
          aria-label="Guided tour"
          className="fixed bottom-4 right-4 z-[130] w-[min(92vw,380px)] rounded-2xl border border-hairline bg-panel p-4 shadow-2xl"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="font-mono text-[8px] uppercase tracking-[0.18em] text-accent">
              Step {index + 1} / {STEPS.length} · {step.tag}
            </div>
            <button
              type="button"
              aria-label="Dismiss tour"
              onClick={() => setOpen(false)}
              className="grid h-6 w-6 place-items-center rounded border border-hairline text-muted transition-colors hover:text-ink"
            >
              <X className="h-3 w-3" />
            </button>
          </div>

          <div className="mt-2 flex gap-1">
            {STEPS.map((item, stepIndex) => (
              <span
                key={item.route}
                className={cn(
                  "h-1 flex-1 rounded-full",
                  stepIndex <= index ? "bg-accent" : "bg-hairline"
                )}
              />
            ))}
          </div>

          <h3 className="mt-3 text-sm font-semibold tracking-tight text-ink">{step.title}</h3>
          <p className="mt-1 text-[11px] leading-5 text-muted">{step.body}</p>

          <div className="mt-3 flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="font-mono text-[9px] uppercase tracking-[0.12em] text-muted transition-colors hover:text-ink"
            >
              Skip tour
            </button>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={back}
                disabled={index === 0}
                className="rounded-md border border-hairline px-2.5 py-1.5 font-mono text-[9px] uppercase tracking-[0.1em] text-muted transition-colors hover:text-ink disabled:opacity-40"
              >
                Back
              </button>
              <button
                type="button"
                data-testid="tour-next"
                onClick={next}
                className="inline-flex items-center gap-1 rounded-md bg-accent px-3 py-1.5 font-mono text-[9px] uppercase tracking-[0.1em] text-canvas transition-transform hover:-translate-y-0.5"
              >
                {index === STEPS.length - 1 ? "Finish" : "Next"}
                {index < STEPS.length - 1 && <ArrowRight className="h-3 w-3" />}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
