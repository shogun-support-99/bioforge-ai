"""Explainable cardiovascular / diabetes risk models with SHAP.

The demo uses a synthetic cohort whose risk-factor directions follow published
cardiometabolic epidemiology (age, blood pressure, cholesterol, glucose, BMI,
max heart rate). It is a transparent teaching model, not a clinical device.

LightGBM boosters are saved as portable .txt files under data/presets/ so the
screens load instantly; SHAP TreeExplainer provides exact per-patient drivers.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[1]
PRESET_DIR = REPO_ROOT / "data" / "presets"
META_PATH = PRESET_DIR / "disease_models.json"

FEATURES = ("age", "systolic_bp", "cholesterol", "glucose", "bmi", "max_hr")

FEATURE_META: dict[str, dict[str, Any]] = {
    "age": {"label": "Age", "unit": "years", "normal": "30-80", "hint": "Advancing age is the strongest non-modifiable risk factor."},
    "systolic_bp": {"label": "Systolic BP", "unit": "mmHg", "normal": "<120", "hint": "Pressure in the arteries when the heart contracts."},
    "cholesterol": {"label": "Total cholesterol", "unit": "mg/dL", "normal": "<200", "hint": "Higher LDL-containing cholesterol accelerates atherogenesis."},
    "glucose": {"label": "Fasting glucose", "unit": "mg/dL", "normal": "70-99", "hint": "Impaired fasting glucose is a hallmark of dysglycemia."},
    "bmi": {"label": "Body-mass index", "unit": "kg/m2", "normal": "18.5-24.9", "hint": "Adiposity drives insulin resistance and vascular risk."},
    "max_hr": {"label": "Max heart rate", "unit": "bpm", "normal": "age-predicted", "hint": "Lower exercise capacity is associated with higher risk."},
}

MODEL_SPECS: dict[str, dict[str, Any]] = {
    "cardiovascular": {
        "label": "Cardiovascular Risk",
        "short": "CVD",
        "model_file": "disease_cvd.txt",
        "accent": "coral",
        "description": "10-year cardiometabolic risk demonstration model.",
    },
    "diabetes": {
        "label": "Diabetes Risk",
        "short": "Diabetes",
        "model_file": "disease_diabetes.txt",
        "accent": "amber",
        "description": "Dysglycemia risk demonstration model.",
    },
}

PRESETS: dict[str, dict[str, float]] = {
    "high": {"age": 72, "systolic_bp": 168, "cholesterol": 285, "glucose": 182, "bmi": 36.5, "max_hr": 92},
    "healthy": {"age": 34, "systolic_bp": 112, "cholesterol": 168, "glucose": 86, "bmi": 22.0, "max_hr": 178},
}


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def _generate_cohort(n: int = 7000, seed: int = 42) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    age = rng.integers(30, 81, n).astype(float)
    bmi = np.clip(rng.normal(27.0, 5.0, n), 18.0, 42.0)
    bp = np.clip(rng.normal(118.0 + 0.35 * (age - 50) + 0.45 * (bmi - 25), 14.0), 90.0, 190.0)
    chol = np.clip(rng.normal(198.0 + 0.55 * (age - 50), 34.0), 120.0, 320.0)
    glucose = np.clip(
        rng.normal(92.0 + 0.30 * (age - 50) + 0.9 * (bmi - 25), 18.0), 70.0, 220.0
    )
    max_hr = np.clip(rng.normal(190.0 - 0.72 * age, 12.0), 60.0, 200.0)

    noise_cvd = rng.normal(0.0, 0.55, n)
    cvd_logit = (
        -3.2
        + 0.070 * (age - 50)
        + 0.018 * (bp - 120)
        + 0.010 * (chol - 200)
        + 0.006 * (glucose - 100)
        + 0.050 * (bmi - 25)
        - 0.011 * (max_hr - 150)
        + noise_cvd
    )
    noise_dm = rng.normal(0.0, 0.50, n)
    dm_logit = (
        -3.2
        + 0.042 * (age - 50)
        + 0.007 * (bp - 120)
        + 0.002 * (chol - 200)
        + 0.040 * (glucose - 100)
        + 0.105 * (bmi - 25)
        - 0.004 * (max_hr - 150)
        + noise_dm
    )

    X = np.column_stack([age, bp, chol, glucose, bmi, max_hr])
    y_cvd = rng.binomial(1, _sigmoid(cvd_logit))
    y_dm = rng.binomial(1, _sigmoid(dm_logit))
    return X, y_cvd, y_dm


def _train_one(X: np.ndarray, y: np.ndarray, model_file: str) -> dict[str, Any]:
    import lightgbm as lgb
    from sklearn.metrics import accuracy_score, roc_auc_score
    from sklearn.model_selection import train_test_split

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    model = lgb.LGBMClassifier(
        n_estimators=360,
        learning_rate=0.05,
        num_leaves=31,
        min_child_samples=35,
        subsample=0.9,
        colsample_bytree=0.9,
        n_jobs=2,
        random_state=42,
        verbose=-1,
    )
    model.fit(X_train, y_train)
    proba = model.predict_proba(X_test)[:, 1]
    auc = float(roc_auc_score(y_test, proba))
    acc = float(accuracy_score(y_test, (proba >= 0.5).astype(int)))
    path = PRESET_DIR / model_file
    path.parent.mkdir(parents=True, exist_ok=True)
    model.booster_.save_model(str(path))
    return {
        "n_total": int(len(y)),
        "n_train": int(len(y_train)),
        "n_test": int(len(y_test)),
        "prevalence": round(float(np.mean(y)), 4),
        "auc": round(auc, 4),
        "accuracy": round(acc, 4),
        "model_file": model_file,
    }


def train_models(force: bool = False) -> dict[str, Any]:
    if META_PATH.exists() and not force:
        meta = json.loads(META_PATH.read_text("utf-8"))
        if all((PRESET_DIR / spec["model_file"]).exists() for spec in MODEL_SPECS.values()):
            return meta

    X, y_cvd, y_dm = _generate_cohort()
    metrics = {
        "cardiovascular": _train_one(X, y_cvd, MODEL_SPECS["cardiovascular"]["model_file"]),
        "diabetes": _train_one(X, y_dm, MODEL_SPECS["diabetes"]["model_file"]),
    }
    meta = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "features": list(FEATURES),
        "feature_meta": FEATURE_META,
        "models": metrics,
        "cohort": "synthetic cardiometabolic cohort (n=7000)",
        "disclaimer": "Synthetic teaching cohort; not a clinical device and not medical advice.",
        "source": "BioForge AI synthetic cohort",
    }
    PRESET_DIR.mkdir(parents=True, exist_ok=True)
    META_PATH.write_text(json.dumps(meta, indent=2), "utf-8")
    return meta


@lru_cache(maxsize=1)
def load_models() -> dict[str, Any]:
    import lightgbm as lgb

    meta = train_models(force=False)
    boosters = {}
    for key, spec in MODEL_SPECS.items():
        path = PRESET_DIR / spec["model_file"]
        if path.exists():
            boosters[key] = lgb.Booster(model_file=str(path))
    return {"boosters": boosters, "meta": meta}


def model_metadata() -> dict[str, Any]:
    try:
        return json.loads(META_PATH.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def risk_tier(risk: float) -> dict[str, str]:
    pct = 100.0 * float(risk)
    if pct < 5:
        return {"label": "LOW", "color": "#10B981", "accent": "emerald"}
    if pct < 15:
        return {"label": "MODERATE", "color": "#00F0FF", "accent": "cyan"}
    if pct < 30:
        return {"label": "HIGH", "color": "#F59E0B", "accent": "amber"}
    return {"label": "VERY HIGH", "color": "#EF4444", "accent": "coral"}


def _shap_values(booster, X: np.ndarray) -> tuple[np.ndarray, float]:
    import shap

    explainer = shap.TreeExplainer(booster)
    values = explainer.shap_values(X)
    if isinstance(values, list):
        values = values[1] if len(values) > 1 else values[0]
    values = np.asarray(values, dtype=float)
    if values.ndim > 1:
        values = values.reshape(values.shape[0], -1)[0]
    base = explainer.expected_value
    if isinstance(base, (list, tuple, np.ndarray)):
        base_arr = np.asarray(base, dtype=float).reshape(-1)
        base = float(base_arr[1] if base_arr.size > 1 else base_arr[0])
    return values.reshape(-1), float(base)


def predict(model_key: str, features: dict[str, float]) -> dict[str, Any]:
    """Predict risk and return SHAP-ranked drivers for one patient."""
    if model_key not in MODEL_SPECS:
        raise KeyError(f"unknown model: {model_key}")
    bundle = load_models()
    booster = bundle["boosters"].get(model_key)
    if booster is None:
        raise RuntimeError(f"model {model_key} is unavailable")

    X = np.array([[float(features.get(name, 0.0)) for name in FEATURES]], dtype=float)
    risk = float(booster.predict(X)[0])
    risk = max(0.0, min(1.0, risk))
    shap_values, base_value = _shap_values(booster, X)

    drivers = []
    for name, value, sv in zip(FEATURES, X[0], shap_values):
        meta = FEATURE_META[name]
        drivers.append(
            {
                "feature": name,
                "label": meta["label"],
                "value": round(float(value), 1),
                "unit": meta["unit"],
                "normal": meta["normal"],
                "hint": meta["hint"],
                "shap": round(float(sv), 5),
                "direction": "increases" if sv >= 0 else "decreases",
                "abs_shap": abs(float(sv)),
            }
        )
    drivers.sort(key=lambda row: row["abs_shap"], reverse=True)
    tier = risk_tier(risk)
    return {
        "model_key": model_key,
        "model_label": MODEL_SPECS[model_key]["label"],
        "risk": round(risk, 4),
        "risk_pct": round(100.0 * risk, 1),
        "tier": tier,
        "base_value": round(base_value, 4),
        "drivers": drivers,
        "top_factors": drivers[:2],
        "features": {name: float(value) for name, value in zip(FEATURES, X[0])},
        "meta": bundle["meta"],
    }


def pubmed_queries(model_key: str, drivers: list[dict[str, Any]]) -> list[str]:
    """Build grounded PubMed queries for the top two SHAP drivers."""
    context = "cardiovascular risk" if model_key == "cardiovascular" else "type 2 diabetes risk"
    queries = []
    for driver in drivers[:2]:
        label = driver["label"]
        queries.append(f"{label} {context}")
    return queries
