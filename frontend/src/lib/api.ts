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
  sa_score?: number | null;
  pains_count?: number;
  brenk_count?: number;
  lipinski_violations?: number;
  // Pareto ranking fields
  pareto_front?: number;
  pareto_crowding?: number;
  pareto_desirability?: number;
  is_pareto_optimal?: boolean;
  [key: string]: unknown;
};

export type HitInspectAlert = {
  name: string;
  catalog: string;
};

export type HitInspectRGroup = {
  key: string;
  label: string;
  smiles: string | null;
  ok: boolean;
};

export type HitInspectProperties = {
  smiles: string;
  formula: string;
  mw: number;
  logp: number;
  hbd: number;
  hba: number;
  tpsa: number;
  rotb: number;
  rings: number;
  heavy_atoms: number;
  qed: number;
  fsp3: number;
  lipinski_violations: number;
  lipinski_pass: boolean;
};

export type HitInspectResponse = {
  ok: boolean;
  name: string;
  smiles: string;
  input_smiles: string;
  svg: string;
  svg_bytes: number;
  width: number;
  height: number;
  properties: HitInspectProperties;
  sa_score: number | null;
  pains: HitInspectAlert[];
  brenk: HitInspectAlert[];
  alert_count: number;
  r_groups: HitInspectRGroup[];
  admet: {
    tox21: number | null;
    tox21_max: number | null;
    herg: number | null;
    admet_model: string;
    tox21_auc?: number | null;
    herg_auc?: number | null;
    tox21_assays?: Record<string, number>;
  };
  closest_fda_drugs: FdaMatch[];
  murcko_scaffold_smiles: string | null;
  applied_transform: { key: string; label: string } | null;
  pareto: boolean;
  status: "LEAD" | "VIABLE" | "MODERATE" | "LIABILITY";
  elapsed_ms: number;
  server: string;
  source: string;
  disclaimer: string;
};

export type FdaMatch = {
  name: string;
  drug_class: string;
  smiles: string;
  tanimoto: number;
};

export type BatchRow = {
  rank: number;
  index: number;
  name: string;
  smiles: string;
  input_smiles: string;
  mw: number;
  logp: number;
  qed: number;
  tpsa: number;
  sa_score: number | null;
  pains_count: number;
  brenk_count: number;
  tox21: number | null;
  herg: number | null;
  closest_fda_drug: string | null;
  closest_fda_class: string | null;
  closest_fda_tanimoto: number | null;
  status: "LEAD" | "VIABLE" | "MODERATE" | "LIABILITY";
  score: number;
};

export type BatchResponse = {
  ok: boolean;
  rows: BatchRow[];
  invalid: { index: number; input: string; error: string }[];
  count: number;
  submitted: number;
  elapsed_ms: number;
  library_size: number;
  source: string;
  disclaimer: string;
};

export type ContactType = "hbond" | "hydrophobic" | "clash" | "covalent";

export type ContactRow = {
  id: string;
  type: ContactType;
  label: string;
  chain: string;
  resi: number;
  resname: string;
  protein_atom: string;
  ligand_atom: string;
  distance: number;
  protein_xyz: [number, number, number];
  ligand_xyz: [number, number, number];
};

export type ContactThresholds = {
  hbond: number;
  hydrophobic: number;
  clash: number;
  covalent?: number;
};

export type ContactSummary = {
  total: number;
  hbond: number;
  hydrophobic: number;
  clash: number;
  covalent?: number;
  residues: number;
  min_distance: number | null;
  top_contact: string | null;
  top_contact_detail?: string;
};

export type ContactPresetSummary = {
  key: string;
  label: string;
  subtitle: string;
  pdb_id: string;
  protein: string;
  mutation: string;
  ligand: string;
  ligand_short: string;
  method: string;
  summary: ContactSummary;
  thresholds: ContactThresholds;
  source: string;
  binding_kcal?: number | null;
  binding_method?: string | null;
  ddg_kcal?: number | null;
  ddg_label?: string | null;
};

export type ContactPresetIndex = {
  ok: boolean;
  generated_at: string;
  thresholds: ContactThresholds;
  presets: ContactPresetSummary[];
  server: string;
};

export type ContactPresetBundle = {
  ok: boolean;
  key: string;
  label: string;
  subtitle: string;
  pdb_id: string;
  protein: string;
  mutation: string;
  ligand: string;
  ligand_short: string;
  method: string;
  chain: string;
  protein_pdb: string;
  ligand_sdf: string;
  ligand_smiles: string | null;
  contacts: ContactRow[];
  summary: ContactSummary;
  thresholds: ContactThresholds;
  source: string;
  notes: string;
  binding_kcal?: number | null;
  binding_method?: string | null;
  ddg_kcal?: number | null;
  ddg_label?: string | null;
};

export type Rfd4Task = {
  id: "monomer" | "egfr_binder" | "braf_binder";
  label: string;
  description: string;
  target: string | null;
  default_length: number;
  default_steps: number;
  min_length: number;
  max_length: number;
  reference_available: boolean;
  reference_source: string | null;
};

export type Rfd4Design = {
  ok: boolean;
  task: Rfd4Task["id"];
  task_label: string;
  target: string | null;
  mmcif_data: string;
  sequence: string;
  source: "Live NVIDIA RFD4-Proteina NIM" | "Cached RFD4-Proteina Reference";
  is_live: boolean;
  cached: boolean;
  reference: boolean;
  retrieved_at: string;
  request_id: string | null;
  model: string;
  clash_fraction: number;
  bond_violations: number;
  residue_count: number;
  structure_residue_count?: number;
  diffusion_steps: number;
  warnings: string[];
  notice: string | null;
  elapsed_ms?: number;
  requested_length?: number;
  requested_diffusion_steps?: number;
  protparam?: Record<string, unknown> | null;
};

export type Rfd4PresetsResponse = {
  ok: boolean;
  endpoint: string;
  timeout_s: number;
  cache_ttl_hours: number;
  tasks: Rfd4Task[];
  designs: Partial<Record<Rfd4Task["id"], Rfd4Design>>;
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

export type SafetyCell = {
  enzyme: string;
  severity: "high" | "moderate" | "low" | "none";
  label: string;
  short: string;
  roles: { role: string; strength: string }[];
  detail: string;
};

export type SafetyMatrixRow = {
  drug: string;
  key: string;
  known: boolean;
  drug_class: string;
  mw: number | null;
  prodrug: boolean;
  cells: SafetyCell[];
};

export type SafetyConflict = {
  id: string;
  enzyme: string;
  severity: "high" | "moderate" | "low";
  victim: string;
  perpetrator: string;
  drugs: string[];
  action: string;
  mechanism: string;
  effect: string;
  recommendation: string;
  source: string;
};

export type SafetyPgxAlert = {
  gene: string;
  phenotype: string;
  genotype: string;
  cpic_level: string;
  risk: string;
  title: string;
  recommendation: string;
  actionability: string;
  variants: string;
  source: string;
  drug: string;
  drug_key: string;
  known: boolean;
};

export type SafetySummary = {
  risk_level: "high" | "moderate" | "low";
  conflict_count: number;
  high_conflicts: number;
  moderate_conflicts: number;
  pgx_count: number;
  high_pgx_alerts: number;
  genes: string[];
  known_drugs: number;
  drug_count: number;
};

export type SafetyInteractions = {
  ok: boolean;
  drugs: string[];
  matrix: SafetyMatrixRow[];
  conflicts: SafetyConflict[];
  pgx_alerts: SafetyPgxAlert[];
  summary: SafetySummary;
  llm: LLMResult | null;
  source: string;
  disclaimer: string;
};

export type FaersEvent = {
  term: string;
  count: number;
  pct: number | null;
  prr: number | null;
  expected: number | null;
  signal: boolean;
};

export type FaersResult = {
  ok: boolean;
  drug: string;
  query?: string;
  total_reports: number;
  all_reports?: number;
  top_events: FaersEvent[];
  serious: { serious: number; non_serious: number; serious_pct: number | null };
  top_prr: number | null;
  top_prr_event: string | null;
  risk_tier: "high" | "moderate" | "low" | "unknown";
  source: string;
  disclaimer?: string;
  error?: string;
  cached: boolean;
  cache_ttl_hours: number;
  cache?: { entries: number; size_kb: number; ttl_hours: number; path: string };
  retrieved_at: string;
};

export type SafetyPreset = {
  id: string;
  label: string;
  target: string;
  co_meds: string[];
  note: string;
  drugs: string[];
  target_profile: {
    key: string;
    name: string;
    drug_class: string;
    mw: number | null;
    known: boolean;
  };
};

export type SafetyPresetsResponse = {
  presets: SafetyPreset[];
  formulary: { key: string; name: string; drug_class: string; mw: number | null; pgx_count: number }[];
  common_co_meds: string[];
  enzymes: string[];
  cache: { entries: number; size_kb: number; ttl_hours: number; path: string };
  source: string;
};

export type DossierLab = "hit-to-lead" | "disease-triage" | "mutation-docking" | "drug-safety";
export type DossierFormat = "pdf" | "sdf" | "pdb" | "csv";

export type EngineInfo = {
  engine: string;
  compute_engine: string;
  enabled: boolean;
  crate: string;
  version: string;
  kernels: string[];
  rayon_threads: number;
  profile: string;
};

export type BenchmarkCase = {
  case: string;
  label: string;
  rust_ms: number;
  python_ms: number;
  speedup_x: number | null;
  rust_contacts?: number;
  python_contacts?: number;
  protein_atoms?: number;
};

export type BenchmarkResponse = {
  ok: boolean;
  generated_at: string;
  engine: EngineInfo;
  cases: BenchmarkCase[];
  all_measured_live: boolean;
};

export type ReceiptResponse = {
  ok: boolean;
  timestamp: string;
  dataset: string;
  receipt: { algorithm: string; hash: string; bytes: number };
  engine: EngineInfo;
  compute_engine: string;
  compute_ms: number;
};

export type ShowcaseStory = {
  id: string;
  title: string;
  subtitle: string;
  lab: DossierLab;
  href: string;
  dataset: string;
  engine_label: string;
  badge: "live" | "cached" | "python-fallback";
  compute_ms: number;
  compute_engine: string;
  receipt: { algorithm: string; hash: string; bytes: number };
  metrics: { label: string; value: string }[];
  payload: Record<string, unknown>;
};

export type DossierDownload = {
  blob: Blob;
  filename: string;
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

async function download(path: string, body: unknown): Promise<DossierDownload> {
  const response = await fetch(BASE + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const payload = (await response.json()) as { detail?: string };
      detail = payload.detail ?? detail;
    } catch {
      /* keep status text */
    }
    throw new Error(detail);
  }
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = /filename="?([^";]+)"?/i.exec(disposition);
  return { blob, filename: match?.[1] ?? "bioforge-dossier" };
}

export type AgentTool =
  | "lookup_chembl"
  | "score_molecule"
  | "search_pubmed"
  | "query_openfda"
  | "compare_mutation_preset"
  | "check_ddi_pgx";

export type AgentAction = {
  label: string;
  route: string;
  kind: "smiles" | "drugs" | "target";
  smiles?: string;
  name?: string;
  drugs?: string[];
  target?: string;
};

export type AgentChatContext = {
  route?: string;
  active_smiles?: string;
  active_metrics?: Record<string, number>;
  active_target?: string;
  active_drugs?: string[];
  active_name?: string;
  active_drug?: string;
};

export type AgentStep = {
  index: number;
  tool: AgentTool;
  label: string;
  args: Record<string, string>;
  ok: boolean;
  latency_ms: number;
  summary: string;
  citation_ids: string[];
};

export type AgentCitation = {
  id: string;
  label: string;
  url: string;
};

export type AgentHistoryMessage = {
  role: "user" | "assistant";
  content: string;
};

export type AgentChatResponse = {
  ok: boolean;
  message: string;
  answer: string;
  steps: AgentStep[];
  citations: AgentCitation[];
  actions: AgentAction[];
  suggestions: string[];
  context?: AgentChatContext;
  planner: "llm" | "heuristic";
  llm: {
    ok: boolean;
    provider: string | null;
    provider_label: string | null;
    model: string | null;
    latency_ms: number;
  } | null;
  max_steps: number;
  elapsed_ms: number;
  source: string;
  disclaimer: string;
  generated_at: string;
};

export type OptimizeMetrics = {
  qed: number;
  mw: number;
  logp: number;
  sa_score: number | null;
  pains_count: number;
  brenk_count: number;
  tox21: number;
  herg: number;
  admet_model?: string | null;
};

export type OptimizeCandidate = OptimizeMetrics & {
  smiles: string;
  name: string;
  transform: string;
  rationale: string;
  verified: boolean;
  source: "llm" | "rdkit-fallback";
  delta: {
    qed: number;
    sa_score: number;
    tox21: number;
    herg: number;
    pains_count: number;
    brenk_count: number;
  };
};

export type AgentOptimizeResponse = {
  ok: boolean;
  base: OptimizeMetrics & { name: string; smiles: string };
  candidates: OptimizeCandidate[];
  fallback: boolean;
  llm: {
    ok: boolean;
    provider: string | null;
    provider_label: string | null;
    model: string | null;
    latency_ms: number;
    error: string | null;
  } | null;
  source: string;
  disclaimer: string;
  elapsed_ms: number;
  generated_at: string;
};


export type PaletteAction =
  | { type: "navigate"; to: string }
  | { type: "benchmark" }
  | { type: "onepage" }
  | { type: "theme" }
  | { type: "methods" }
  | { type: "verify" }
  | { type: "copy" }
  | { type: "agent" }
  | { type: "bench" }
  | { type: "tour" };

export type PaletteItem = {
  id: string;
  label: string;
  category: string;
  group: string;
  subtitle: string;
  keywords: string[];
  search: string;
  action: PaletteAction;
};

export type PaletteGroup = {
  key: string;
  label: string;
  items: PaletteItem[];
};

export type PaletteIndexResponse = {
  ok: boolean;
  timestamp: string;
  groups: PaletteGroup[];
  count: number;
  engine: EngineInfo;
  source: string;
};

export type PaletteSearchResult = PaletteItem & {
  score: number;
  match: string;
};

export type PaletteSearchResponse = {
  ok: boolean;
  timestamp: string;
  query: string;
  results: PaletteSearchResult[];
  count: number;
  total_indexed: number;
  compute_engine: string;
  compute_ms: number;
  engine: EngineInfo;
};

export const api = {
  health: () => request<Health>("/api/health"),
  agentChat: (body: {
    message: string;
    history: AgentHistoryMessage[];
    messages?: AgentHistoryMessage[];
    route: string;
    context?: AgentChatContext;
  }) =>
    request<AgentChatResponse>("/api/agent/chat", { method: "POST", body: JSON.stringify(body) }),
  agentOptimize: (body: {
    smiles: string;
    name?: string;
    metrics?: Record<string, number>;
    context?: AgentChatContext;
  }) =>
    request<AgentOptimizeResponse>("/api/agent/optimize", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  contactPresets: () => request<ContactPresetIndex>("/api/contacts/presets"),
  contactPreset: (key: string) => request<ContactPresetBundle>(`/api/contacts/preset/${key}`),
  hitToLeadPreset: () => request<HitToLeadPreset>("/api/hit-to-lead/preset"),
  hitToLeadRun: (body: { target: string; seed_smiles: string; analog_count: number; dock?: boolean }) =>
    request<HitToLeadRunResponse>("/api/hit-to-lead/run", { method: "POST", body: JSON.stringify(body) }),
  hitToLeadInspect: (body: { smiles: string; name?: string; transform?: string; theme?: "light" | "dark" }) =>
    request<HitInspectResponse>("/api/hit-to-lead/inspect", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  hitToLeadBatch: (body: { smiles: string[]; theme?: "light" | "dark" }) =>
    request<BatchResponse>("/api/hit-to-lead/batch", { method: "POST", body: JSON.stringify(body) }),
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
  rfd4Presets: () => request<Rfd4PresetsResponse>("/api/mutation-docking/rfd4/presets"),
  rfd4Design: (body: { task: Rfd4Task["id"]; length: number; diffusion_steps: number; force_live?: boolean }) =>
    request<Rfd4Design>("/api/mutation-docking/rfd4/design", { method: "POST", body: JSON.stringify(body) }),
  mutationFold: (body: Record<string, unknown>) =>
    request<Record<string, unknown>>("/api/mutation-docking/fold", { method: "POST", body: JSON.stringify(body) }),
  mutationAnalyze: (body: Record<string, unknown>) =>
    request<LLMResult>("/api/mutation-docking/analyze", { method: "POST", body: JSON.stringify(body) }),
  safetyPresets: () => request<SafetyPresetsResponse>("/api/safety/presets"),
  safetyFaers: (drug: string) =>
    request<FaersResult>("/api/safety/openfda/" + encodeURIComponent(drug)),
  safetyInteractions: (body: { drugs: string[]; include_llm?: boolean }) =>
    request<SafetyInteractions>("/api/safety/interactions", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  dossier: (body: {
    lab: DossierLab;
    format: DossierFormat;
    title?: string;
    context: Record<string, unknown>;
  }) => download("/api/export/dossier", body),
  onepageDossier: (body: { lab: DossierLab; format?: "pdf"; title?: string; context?: Record<string, unknown> }) =>
    download("/api/export/onepage", { format: "pdf", ...body }),
  showcaseStories: () => request<{ ok: boolean; stories: ShowcaseStory[] }>("/api/showcase/stories"),
  systemPalette: () => request<PaletteIndexResponse>("/api/system/palette"),
  systemPaletteSearch: (body: { query: string; limit?: number; group?: string }) =>
    request<PaletteSearchResponse>("/api/system/palette/search", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  systemEngine: () => request<EngineInfo & { ok: boolean; timestamp: string }>("/api/system/engine"),
  systemBenchmark: () => request<BenchmarkResponse>("/api/system/benchmark", { method: "POST" }),
  systemReceipt: (body: { dataset: string; payload: Record<string, unknown> }) =>
    request<ReceiptResponse>("/api/system/receipt", { method: "POST", body: JSON.stringify(body) }),
};
