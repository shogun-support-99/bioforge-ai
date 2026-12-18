import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Compass, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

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
        title="Quick Tour · 30-second guided walkthrough"
        aria-label="Quick Tour"
        className={cn(
          "inline-flex h-9 w-9 items-center justify-center rounded-lg border border-hairline bg-panel text-[11px] font-semibold text-muted transition-colors hover:border-hairline-hover hover:text-ink",
          variant === "landing" && "px-3"
        )}
      >
        <Compass className="h-4 w-4" strokeWidth={1.5} />
        <span className="sr-only">Quick Tour</span>
      </button>

      {open &&
        createPortal(
        <div
          data-testid="guided-tour"
          role="dialog"
          aria-label="Guided tour"
          className="fixed bottom-5 right-5 z-[130] w-[min(92vw,390px)] rounded-xl border border-hairline bg-panel p-5 shadow-panel"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="text-[10px] font-semibold uppercase tracking-[0.1em] text-accent-strong">
              Step {index + 1} / {STEPS.length} · {step.tag}
            </div>
            <button
              type="button"
              aria-label="Dismiss tour"
              onClick={() => setOpen(false)}
              className="grid h-6 w-6 place-items-center rounded-md border border-hairline text-muted transition-colors hover:bg-elevated hover:text-ink"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="mt-3 flex gap-1">
            {STEPS.map((item, stepIndex) => (
              <span
                key={item.route}
                className={cn("h-1 flex-1 rounded-full", stepIndex <= index ? "bg-accent" : "bg-hairline")}
              />
            ))}
          </div>

          <h3 className="mt-4 text-base font-semibold tracking-tight text-ink">{step.title}</h3>
          <p className="mt-1.5 text-xs leading-6 text-muted">{step.body}</p>

          <div className="mt-4 flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="text-[11px] font-medium text-muted transition-colors hover:text-ink"
            >
              Skip tour
            </button>
            <div className="flex items-center gap-1.5">
              <Button type="button" variant="secondary" size="sm" onClick={back} disabled={index === 0}>
                Back
              </Button>
              <Button type="button" size="sm" data-testid="tour-next" onClick={next}>
                {index === STEPS.length - 1 ? "Finish" : "Next"}
                {index < STEPS.length - 1 && <ArrowRight className="h-3 w-3" />}
              </Button>
            </div>
          </div>
        </div>,
        document.body
      )}
    </>
  );
}
