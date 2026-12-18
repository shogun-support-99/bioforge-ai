import { Activity } from "lucide-react";
import { cn, fixed, pct } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";

export type ProtParamProfile = {
  ok?: boolean;
  sequence_length?: number;
  mw_kda?: number | null;
  isoelectric_point?: number | null;
  gravy?: number | null;
  instability_index?: number | null;
  is_stable?: boolean;
  aromaticity?: number | null;
  helix_frac?: number | null;
  turn_frac?: number | null;
  sheet_frac?: number | null;
  source?: string;
  [key: string]: unknown;
};

type Props = {
  profile?: ProtParamProfile | null;
  title?: string;
  className?: string;
  compact?: boolean;
};

function Cell({
  label,
  value,
  unit,
  testId,
  tone,
}: {
  label: string;
  value: string;
  unit?: string;
  testId: string;
  tone?: "safe" | "alert";
}) {
  return (
    <div
      data-testid={testId}
      className={cn(
        "rounded-lg border border-hairline bg-canvas/60 px-2.5 py-2",
        tone === "alert" && "border-alert/25 bg-alert/[0.06]"
      )}
    >
      <div className="font-mono text-[8px] uppercase tracking-[0.14em] text-muted">{label}</div>
      <div
        className={cn(
          "mt-1 font-mono text-[13px] font-semibold leading-none text-ink",
          tone === "alert" && "text-alert",
          tone === "safe" && "text-safe"
        )}
      >
        {value}
        {unit && <span className="ml-1 text-[8px] font-normal text-muted">{unit}</span>}
      </div>
    </div>
  );
}

/** BioPython ProtParam developability telemetry for RFD4 / ESMFold sequences. */
export function DevelopabilityCards({ profile, title = "Developability", className, compact = false }: Props) {
  if (!profile || profile.ok === false) return null;
  const unstable = profile.is_stable === false;
  return (
    <div data-testid="protparam-cards" className={cn("bento-shell p-4", className)}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="eyebrow flex items-center gap-2">
          <Activity className="h-3 w-3 text-accent-strong" /> {title}
        </div>
        <Badge tone={unstable ? "alert" : "safe"}>
          {unstable ? "instability ≥ 40 · unstable" : "instability < 40 · stable"}
        </Badge>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Cell testId="protparam-mw" label="MW" value={fixed(profile.mw_kda, 2)} unit="kDa" />
        <Cell testId="protparam-pi" label="Isoelectric pI" value={fixed(profile.isoelectric_point, 2)} />
        <Cell
          testId="protparam-gravy"
          label="GRAVY"
          value={fixed(profile.gravy, 3)}
          tone={(profile.gravy ?? 0) < 0 ? "safe" : undefined}
        />
        <Cell
          testId="protparam-instability"
          label="Instability"
          value={fixed(profile.instability_index, 2)}
          tone={unstable ? "alert" : "safe"}
        />
      </div>

      {!compact && (
        <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Cell testId="protparam-aromaticity" label="Aromaticity" value={fixed(profile.aromaticity, 3)} />
          <Cell testId="protparam-helix" label="Helix" value={pct(profile.helix_frac, 1)} />
          <Cell testId="protparam-turn" label="Turn" value={pct(profile.turn_frac, 1)} />
          <Cell testId="protparam-sheet" label="Sheet" value={pct(profile.sheet_frac, 1)} />
        </div>
      )}

      <div className="mt-2 flex flex-wrap items-center justify-between gap-1 font-mono text-[8px] text-muted">
        <span>{profile.source ?? "BioPython ProtParam · ProteinAnalysis"}</span>
        <span>{profile.sequence_length ?? "--"} aa · GRAVY negative = hydrophilic</span>
      </div>
    </div>
  );
}
