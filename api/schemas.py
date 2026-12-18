"""Pydantic contracts for the BioForge AI API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

DEFAULT_SEED_SMILES = "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1"


class HealthResponse(BaseModel):
    status: str
    cpu_pct: float
    ram_used_gb: float
    ram_total_gb: float
    disk_free_gb: float
    disk_total_gb: float
    cache: dict[str, Any]
    providers: list[dict[str, Any]]
    free_models: int
    policy: str
    timestamp: str


class HitToLeadRunRequest(BaseModel):
    target: str = Field(default="EGFR", min_length=1, max_length=40)
    seed_smiles: str = Field(default=DEFAULT_SEED_SMILES, min_length=1, max_length=400)
    analog_count: int = Field(default=15, ge=5, le=15)
    dock: bool = True

    @field_validator("seed_smiles")
    @classmethod
    def strip_smiles(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("seed_smiles must not be empty")
        return value


class HitInspectRequest(BaseModel):
    """Server-side 2D/liability inspection request."""

    smiles: str = Field(min_length=1, max_length=400)
    name: str | None = Field(default=None, max_length=80)
    transform: str | None = Field(default=None, max_length=24)
    theme: Literal["light", "dark"] | None = Field(default=None, description="Optional 2D depiction theme")

    @field_validator("smiles")
    @classmethod
    def strip_inspect_smiles(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("smiles must not be empty")
        return value


class HitBatchRequest(BaseModel):
    """Parallel batch screen for 2-25 row-oriented SMILES strings.

    Each row is either a bare SMILES or "SMILES,Name"; invalid rows are
    reported individually instead of failing the whole request.
    """

    smiles: list[str] = Field(min_length=2, max_length=25)
    theme: Literal["light", "dark"] | None = Field(default=None, description="Optional 2D depiction theme")

    @field_validator("smiles")
    @classmethod
    def clean_rows(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for value in values:
            text = str(value).strip()
            if not text:
                continue
            cleaned.append(text[:500])
        if len(cleaned) < 2:
            raise ValueError("at least two SMILES rows are required")
        return cleaned


class DockRequest(BaseModel):
    smiles: str = Field(min_length=1, max_length=400)
    name: str | None = None


class CritiqueRequest(BaseModel):
    target: str = "EGFR"
    seed_smiles: str = DEFAULT_SEED_SMILES
    chembl: dict[str, Any] = Field(default_factory=dict)
    candidates: list[dict[str, Any]] = Field(min_length=1, max_length=30)
    dock: dict[str, Any] | None = None
    dock_name: str | None = None


class DiseaseTriageRequest(BaseModel):
    model_key: Literal["cardiovascular", "diabetes"] = "cardiovascular"
    features: dict[str, float] = Field(
        default_factory=lambda: {
            "age": 72,
            "systolic_bp": 168,
            "cholesterol": 285,
            "glucose": 182,
            "bmi": 36.5,
            "max_hr": 92,
        }
    )
    include_pubmed: bool = True
    include_llm: bool = False


class MutationFoldRequest(BaseModel):
    sequence: str = Field(min_length=8, max_length=1024)
    mutation: str = Field(default="T790M", min_length=3, max_length=12)
    offset: int = Field(default=0, ge=-999, le=9999)
    ligand_smiles: str = Field(default=DEFAULT_SEED_SMILES, min_length=1, max_length=400)
    dock: bool = True


class Rfd4DesignRequest(BaseModel):
    """RFD4-Proteina generation controls for the Module 3 design workbench."""

    task: Literal["monomer", "egfr_binder", "braf_binder"] = "monomer"
    length: int = Field(default=60, ge=30, le=160)
    diffusion_steps: int = Field(default=20, ge=10, le=100)
    force_live: bool = False

    @model_validator(mode="after")
    def validate_binder_length(self):
        if self.task != "monomer" and not 40 <= self.length <= 100:
            raise ValueError("binder length must be between 40 and 100 residues")
        return self


class MutationAnalyzeRequest(BaseModel):
    wt_score: float = -7.78
    mut_score: float = -7.14
    wt_contact: float = 3.18
    mut_contact: float = 3.69
    mutation: str = "T790M"


class SafetyInteractionsRequest(BaseModel):
    """Request for the curated CYP450/PGx interaction check.

    The first drug is treated as the index compound by the UI; the backend
    evaluates every unordered pair. Two to six distinct names are accepted so
    the studio can model a target plus up to four co-prescribed drugs.
    """

    drugs: list[str] = Field(min_length=2, max_length=6)
    include_llm: bool = False

    @field_validator("drugs")
    @classmethod
    def clean_drugs(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for value in values:
            text = value.strip()
            if not text:
                continue
            key = text.lower()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(text[:80])
        if len(cleaned) < 2:
            raise ValueError("at least two distinct drugs are required")
        return cleaned


class AgentChatMessage(BaseModel):
    role: Literal["user", "assistant"] = "user"
    content: str = Field(min_length=1, max_length=4000)


class AgentChatContext(BaseModel):
    """Live active-screen state shipped with every BioAgent turn."""

    route: str | None = Field(default=None, max_length=120)
    active_smiles: str | None = Field(default=None, max_length=400)
    active_metrics: dict[str, Any] = Field(default_factory=dict)
    active_target: str | None = Field(default=None, max_length=120)
    active_drugs: list[str] = Field(default_factory=list, max_length=6)
    active_name: str | None = Field(default=None, max_length=80)
    active_drug: str | None = Field(default=None, max_length=80)


class AgentChatRequest(BaseModel):
    message: str | None = Field(default=None, min_length=1, max_length=800)
    history: list[AgentChatMessage] = Field(default_factory=list, max_length=12)
    messages: list[AgentChatMessage] = Field(default_factory=list, max_length=24)
    route: str | None = Field(default=None, max_length=120)
    context: AgentChatContext | None = None

    @model_validator(mode="after")
    def require_turn(self):
        if self.message is None and not any(m.role == "user" for m in self.messages):
            raise ValueError("message or a user message in messages is required")
        return self


class AgentOptimizeRequest(BaseModel):
    """Active lead plus optional live metrics for BioAgent auto-optimization."""

    smiles: str = Field(min_length=2, max_length=400)
    name: str | None = Field(default=None, max_length=80)
    metrics: dict[str, Any] = Field(default_factory=dict)
    context: AgentChatContext | None = None


class DossierRequest(BaseModel):
    """Two-page PDF dossier or raw scientific artifact export."""

    lab: Literal["hit-to-lead", "disease-triage", "mutation-docking", "drug-safety"]
    format: Literal["pdf", "sdf", "pdb", "csv"] = "pdf"
    title: str | None = Field(default=None, max_length=120)
    context: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    detail: str


class ReceiptRequest(BaseModel):
    """Dataset payload for a SHA-256 provenance receipt."""

    dataset: str = Field(default="", max_length=200)
    payload: dict[str, Any] = Field(default_factory=dict)


class PaletteSearchRequest(BaseModel):
    """Fuzzy command-palette search across actions, modules, targets and drugs."""

    query: str = Field(default="", max_length=120)
    limit: int = Field(default=20, ge=1, le=100)
    group: str | None = Field(default=None, max_length=40)
