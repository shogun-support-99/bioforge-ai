export type Provider = {
  name: string;
  label: string;
  configured: boolean;
  free_model_count: number;
};

export type Health = {
  status: string;
  cpu_pct: number;
  ram_used_gb: number;
  ram_total_gb: number;
  disk_free_gb: number;
  disk_total_gb: number;
  cache: Record<string, unknown>;
  providers: Provider[];
  free_models: number;
  policy: string;
  timestamp: string;
};

export type DockResult = {
  ok: boolean;
  engine?: string;
  provider?: string;
  scores?: number[];
  poses_sdf?: string;
  top_pose_sdf?: string;
  error?: string;
  [key: string]: unknown;
};

export type Candidate = {
  name: string;
  smiles: string;
  transform: string;
  mw: number;
  logp: number;
  qed: number;
  tox21: number;
  tox21_max?: number;
  herg: number;
  score: number;
  lipinski_violations?: number;
  [key: string]: unknown;
};

export type HitToLeadBundle = {
  target: string;
  seed_name?: string;
  seed_smiles: string;
  protein_preset?: string;
  pocket_center?: number[];
  box_size?: number;
  chembl: Record<string, unknown>;
  candidates: Candidate[];
  top_candidate: Candidate;
  top_dock: DockResult | null;
  seed_dock?: DockResult | null;
  notes?: string;
  [key: string]: unknown;
};

export type HitToLeadPreset = {
  bundle: HitToLeadBundle;
  seed: Record<string, unknown>;
  protein_pdb: string;
  protein_preset: string;
  pocket_center: number[];
  box_size: number;
};

export type HitToLeadRunResponse = {
  target: string;
  seed_smiles: string;
  seed: Record<string, unknown>;
  chembl: Record<string, unknown>;
  candidates: Candidate[];
  top_candidate: Candidate;
  top_dock: DockResult | null;
  protein_pdb: string;
  protein_preset: string;
  pocket_center: number[];
  box_size: number;
};

export type LLMResult = {
  ok: boolean;
  text: string;
  provider?: string | null;
  provider_label?: string | null;
  model?: string | null;
  latency_ms?: number;
  error?: string | null;
  attempts?: unknown[];
  [key: string]: unknown;
};

export type Driver = {
  feature: string;
  label: string;
  value: number;
  unit: string;
  shap: number;
  direction: string;
  abs_shap: number;
  normal: string;
  hint: string;
};

export type DiseaseResult = {
  model_key: string;
  model_label: string;
  risk: number;
  risk_pct: number;
  tier: { label: string; color?: string; [key: string]: unknown };
  base_value: number;
  drivers: Driver[];
  top_factors: Driver[];
  features: Record<string, number>;
  meta: Record<string, unknown>;
};

export type DiseaseResponse = {
  prediction: DiseaseResult;
  model_meta: Record<string, unknown>;
  evidence: { driver: Driver; papers: Record<string, unknown> }[];
  llm: LLMResult | null;
};

export type MutationBundle = {
  target: string;
  mutation: string;
  ligand_name: string;
  ligand_smiles: string;
  pocket_center: number[];
  box_size: number;
  wt: Record<string, unknown>;
  mutant: Record<string, unknown>;
  delta: { kcal_mol: number; direction: string; gatekeeper_contact_delta_a: number };
  notes: string;
  [key: string]: unknown;
};

export type MutationPreset = {
  bundle: MutationBundle;
  wt_pdb: string;
  mutant_pdb: string;
  pocket_center: number[];
  box_size: number;
};

const BASE = import.meta.env.VITE_API_BASE ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = (await response.json()) as { detail?: string };
      detail = body.detail ?? detail;
    } catch {
      /* keep status text */
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => request<Health>("/api/health"),
  hitToLeadPreset: () => request<HitToLeadPreset>("/api/hit-to-lead/preset"),
  hitToLeadRun: (body: { target: string; seed_smiles: string; analog_count: number; dock?: boolean }) =>
    request<HitToLeadRunResponse>("/api/hit-to-lead/run", { method: "POST", body: JSON.stringify(body) }),
  hitToLeadDock: (body: { smiles: string; name?: string }) =>
    request<{ dock: DockResult; protein_pdb: string; name: string | null }>("/api/hit-to-lead/dock", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  hitToLeadCritique: (body: Record<string, unknown>) =>
    request<LLMResult>("/api/hit-to-lead/critique", { method: "POST", body: JSON.stringify(body) }),
  diseasePredict: (body: Record<string, unknown>) =>
    request<DiseaseResponse>("/api/disease-triage/predict", { method: "POST", body: JSON.stringify(body) }),
  mutationPreset: () => request<MutationPreset>("/api/mutation-docking/preset"),
  mutationFold: (body: Record<string, unknown>) =>
    request<Record<string, unknown>>("/api/mutation-docking/fold", { method: "POST", body: JSON.stringify(body) }),
  mutationAnalyze: (body: Record<string, unknown>) =>
    request<LLMResult>("/api/mutation-docking/analyze", { method: "POST", body: JSON.stringify(body) }),
};
