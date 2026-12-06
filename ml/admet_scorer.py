"""ADMET scoring with cached PyTDC Tox21 + hERG LightGBM models.

Features: 1024-bit Morgan fingerprint (radius 2) + six normalised descriptors.
Models are trained once from TDC and saved as portable LightGBM .txt boosters
under data/presets/, so a fresh clone loads instantly without retraining.

If a model file is unavailable, a transparent structural-alert heuristic is
used and the result is labelled as such. This is a research demo, not a
regulatory toxicity assessment.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from rdkit import Chem
from rdkit.Chem import AllChem, Crippen, Descriptors, Lipinski

from core import chem_utils

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[1]
PRESET_DIR = REPO_ROOT / "data" / "presets"
TDC_DIR = REPO_ROOT / "data" / "tdc"
META_PATH = PRESET_DIR / "admet_models.json"
FP_BITS = 1024
FP_RADIUS = 2
N_ESTIMATORS = 260
LEARNING_RATE = 0.07
RANDOM_STATE = 42

TOX21_LABELS = (
    "NR-AR",
    "NR-AR-LBD",
    "NR-AhR",
    "NR-Aromatase",
    "NR-ER",
    "NR-ER-LBD",
    "NR-PPAR-gamma",
    "SR-ARE",
    "SR-ATAD5",
    "SR-HSE",
    "SR-MMP",
    "SR-p53",
)


def _model_path(label: str) -> Path:
    safe = label.replace("/", "_").replace(" ", "_")
    return PRESET_DIR / f"admet_tox21_{safe}.txt"


HERG_PATH = PRESET_DIR / "admet_herg.txt"


def _features(smiles_list: list[str]) -> np.ndarray:
    rows = []
    for smiles in smiles_list:
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            raise ValueError(f"invalid SMILES: {smiles[:60]}")
        fp = AllChem.GetMorganFingerprintAsBitVect(mol, FP_RADIUS, nBits=FP_BITS)
        bits = np.zeros((FP_BITS,), dtype=np.float32)
        for idx in fp.GetOnBits():
            bits[idx] = 1.0
        desc = np.array(
            [
                Descriptors.MolWt(mol) / 500.0,
                Crippen.MolLogP(mol) / 5.0,
                Descriptors.TPSA(mol) / 140.0,
                Lipinski.NumHDonors(mol) / 5.0,
                Lipinski.NumHAcceptors(mol) / 10.0,
                Lipinski.NumRotatableBonds(mol) / 10.0,
            ],
            dtype=np.float32,
        )
        rows.append(np.concatenate([bits, desc]))
    return np.vstack(rows)


def _train_one(df, label: str, model_path: Path) -> dict[str, Any]:
    import lightgbm as lgb
    from sklearn.metrics import accuracy_score, roc_auc_score
    from sklearn.model_selection import train_test_split

    df = df.dropna(subset=["Drug", "Y"]).copy()
    df["Y"] = df["Y"].astype(int)
    X = _features(df["Drug"].tolist())
    y = df["Y"].to_numpy()

    stratify = y if len(np.unique(y)) > 1 else None
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=RANDOM_STATE, stratify=stratify
    )
    model = lgb.LGBMClassifier(
        n_estimators=N_ESTIMATORS,
        learning_rate=LEARNING_RATE,
        num_leaves=31,
        min_child_samples=18,
        subsample=0.9,
        colsample_bytree=0.8,
        class_weight="balanced",
        n_jobs=2,
        random_state=RANDOM_STATE,
        verbose=-1,
    )
    model.fit(X_train, y_train)
    proba = model.predict_proba(X_test)[:, 1]
    auc = float(roc_auc_score(y_test, proba)) if len(np.unique(y_test)) > 1 else None
    acc = float(accuracy_score(y_test, (proba >= 0.5).astype(int)))
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model.booster_.save_model(str(model_path))
    return {
        "label": label,
        "n_total": int(len(y)),
        "n_train": int(len(y_train)),
        "n_test": int(len(y_test)),
        "positives": int(y.sum()),
        "auc": round(auc, 4) if auc is not None else None,
        "accuracy": round(acc, 4),
        "model_file": model_path.name,
    }


def train_models(force: bool = False) -> dict[str, Any]:
    """Train Tox21 (12 assays) + hERG and save portable boosters + metadata."""
    from tdc.single_pred import Tox

    if META_PATH.exists() and not force:
        meta = json.loads(META_PATH.read_text("utf-8"))
        if all((PRESET_DIR / m["model_file"]).exists() for m in meta.get("tox21", {}).values()) and HERG_PATH.exists():
            return meta

    started = time.perf_counter()
    TDC_DIR.mkdir(parents=True, exist_ok=True)
    tox_metrics: dict[str, Any] = {}
    for label in TOX21_LABELS:
        try:
            data = Tox(name="tox21", label_name=label, path=str(TDC_DIR))
            metrics = _train_one(data.get_data(), label, _model_path(label))
            tox_metrics[label] = metrics
            print(f"trained Tox21 {label}: AUC={metrics['auc']} n={metrics['n_total']}")
        except Exception as exc:  # noqa: BLE001
            log.warning("Tox21 %s training failed: %s", label, exc)
            print(f"FAILED Tox21 {label}: {type(exc).__name__}: {exc}")

    herg_metrics: dict[str, Any] = {}
    try:
        data = Tox(name="herg", path=str(TDC_DIR))
        herg_metrics = _train_one(data.get_data(), "hERG", HERG_PATH)
        print(f"trained hERG: AUC={herg_metrics['auc']} n={herg_metrics['n_total']}")
    except Exception as exc:  # noqa: BLE001
        log.warning("hERG training failed: %s", exc)
        print(f"FAILED hERG: {type(exc).__name__}: {exc}")

    aucs = [m["auc"] for m in tox_metrics.values() if m.get("auc") is not None]
    meta = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "features": f"Morgan {FP_BITS} bits r{FP_RADIUS} + 6 descriptors",
        "tox21": tox_metrics,
        "tox21_mean_auc": round(float(np.mean(aucs)), 4) if aucs else None,
        "herg": herg_metrics,
        "elapsed_s": round(time.perf_counter() - started, 1),
        "source": "Therapeutics Data Commons (PyTDC)",
        "disclaimer": "Research demo only; not a regulatory toxicity assessment.",
    }
    PRESET_DIR.mkdir(parents=True, exist_ok=True)
    META_PATH.write_text(json.dumps(meta, indent=2), "utf-8")
    return meta


@lru_cache(maxsize=1)
def load_models() -> dict[str, Any]:
    """Load cached boosters; train them if missing."""
    import lightgbm as lgb

    meta = train_models(force=False)
    models: dict[str, Any] = {}
    for label in TOX21_LABELS:
        path = _model_path(label)
        if path.exists():
            models[label] = lgb.Booster(model_file=str(path))
    if HERG_PATH.exists():
        models["hERG"] = lgb.Booster(model_file=str(HERG_PATH))
    return {"models": models, "meta": meta}


def model_metadata() -> dict[str, Any]:
    try:
        return json.loads(META_PATH.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _heuristic_tox21(mol: Chem.Mol) -> float:
    alerts = 0
    patterns = (
        "[N+](=O)[O-]",          # nitro
        "c1ccccc1N",             # aniline
        "C1OC1",                 # epoxide
        "C=C[C=O]",              # Michael acceptor
        "[Cl,Br,I]c1ccccc1",     # aromatic halogen
        "S(=O)(=O)N",            # sulfonamide
    )
    for smarts in patterns:
        if mol.HasSubstructMatch(Chem.MolFromSmarts(smarts)):
            alerts += 1
    return float(min(0.95, 0.06 + 0.11 * alerts))


def _heuristic_herg(mol: Chem.Mol) -> float:
    basic = mol.HasSubstructMatch(Chem.MolFromSmarts("[NX3;H0,H1;!$(NC=O)]"))
    aromatic_halogen = mol.HasSubstructMatch(Chem.MolFromSmarts("[Cl,Br,I]c1ccccc1"))
    logp = Crippen.MolLogP(mol)
    score = 0.08
    if basic:
        score += 0.22
    if logp > 3:
        score += 0.12
    if Descriptors.MolWt(mol) > 400:
        score += 0.08
    if aromatic_halogen:
        score += 0.08
    return float(min(0.95, score))


def predict_batch(smiles_list: list[str]) -> list[dict[str, Any]]:
    """Predict Tox21 (mean of 12 assays) and hERG probabilities for each SMILES."""
    if not smiles_list:
        return []
    try:
        bundle = load_models()
        models = bundle["models"]
        meta = bundle["meta"]
    except Exception as exc:  # noqa: BLE001
        log.warning("ADMET models unavailable, using heuristics: %s", exc)
        models = {}
        meta = {"source": "heuristic", "tox21_mean_auc": None, "herg": {}}

    X = None
    if models:
        try:
            X = _features(smiles_list)
        except Exception as exc:  # noqa: BLE001
            log.warning("feature extraction failed: %s", exc)
            X = None

    results = []
    for index, smiles in enumerate(smiles_list):
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            results.append({"tox21": 0.5, "tox21_max": 0.5, "herg": 0.5, "admet_model": "invalid"})
            continue
        if X is not None:
            tox_probs = {}
            for label in TOX21_LABELS:
                booster = models.get(label)
                if booster is not None:
                    tox_probs[label] = float(booster.predict(X[index : index + 1])[0])
            herg = float(models["hERG"].predict(X[index : index + 1])[0]) if "hERG" in models else _heuristic_herg(mol)
            if tox_probs:
                values = list(tox_probs.values())
                tox21 = float(np.mean(values))
                tox21_max = float(np.max(values))
                model_label = "TDC Tox21 x12 + hERG LightGBM"
            else:
                tox21 = _heuristic_tox21(mol)
                tox21_max = tox21
                model_label = "structural-alert heuristic"
        else:
            tox_probs = {}
            tox21 = _heuristic_tox21(mol)
            tox21_max = tox21
            herg = _heuristic_herg(mol)
            model_label = "structural-alert heuristic"

        results.append(
            {
                "tox21": round(max(0.0, min(1.0, tox21)), 4),
                "tox21_max": round(max(0.0, min(1.0, tox21_max)), 4),
                "herg": round(max(0.0, min(1.0, herg)), 4),
                "tox21_assays": {k: round(v, 4) for k, v in tox_probs.items()},
                "admet_model": model_label,
                "tox21_auc": meta.get("tox21_mean_auc"),
                "herg_auc": (meta.get("herg") or {}).get("auc"),
            }
        )
    return results


def score_smiles(smiles: str) -> dict[str, Any]:
    row = predict_batch([smiles])[0]
    row.update(chem_utils.ligand_properties(smiles))
    return row
