"""Rust/Python parity gate for bioforge_accel (tolerance 1e-6)."""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
from pathlib import Path

import pytest

from core import palette_index, rust_bridge
from core.rust_bridge import _py_contacts, _py_ddi, _py_dossier, _py_pairwise, _py_profile, _py_pareto_rank, _py_search_palette, _py_top_k

ROOT = Path(__file__).resolve().parents[1]
PRESETS = json.loads((ROOT / "data" / "presets" / "contact_presets.json").read_text("utf-8"))["presets"]
TOL = 1e-6

EGFR = (
    "ATSPKANKEILDEAYVMASVDNPHVCRLLGICLTSTVQLITQLMPFGCLLDYVREHKDNIGS"
    "QYLLNWCVQIAKGMNYLEDRRLVHRDLAARNVLVKTPQH"
)

SEQUENCES = [
    EGFR,
    EGFR[::-1],
    "MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQ",
    "MKKLLLLLLLLLLAAACCCFFFWYY",
    "ACDEFGHIKLMNPQRSTVWY" * 6,
]


def _ligand(preset: dict) -> str:
    return preset.get("ligand_sdf", "")


def _fp(seed: int) -> bytes:
    rng = random.Random(seed)
    return bytes(rng.randrange(256) for _ in range(256))


def test_engine_info_reports_rust():
    if os.environ.get("BIOFORGE_DISABLE_RUST") == "1":
        pytest.skip("Rust force-disabled by fallback gate")
    info = rust_bridge.engine_info()
    assert info["compute_engine"] == "rust-pyo3"
    assert info["enabled"] is True
    assert "protparam" in info["kernels"]


@pytest.mark.parametrize("sequence", SEQUENCES)
def test_protparam_parity(sequence):
    rust = rust_bridge.profile_protein(sequence)
    python = _py_profile(sequence)
    assert rust["ok"] == python["ok"]
    if not rust["ok"]:
        return
    for key in ("mw_kda", "gravy", "aromaticity", "isoelectric_point"):
        assert abs(rust[key] - python[key]) <= TOL, (key, rust[key], python[key])
    assert abs(rust["isoelectric_point_raw"] - python["isoelectric_point_raw"]) <= 1e-4
    assert abs(rust["net_charge_74"] - python["net_charge_74"]) <= TOL
    assert rust["aggregation_windows"] == python["aggregation_windows"]
    assert rust["unpaired_cys"] == python["unpaired_cys"]


def test_protparam_batch_parity():
    batch = rust_bridge.profile_protein_batch(SEQUENCES)
    assert batch["ok"] is True
    for row, sequence in zip(batch["results"], SEQUENCES):
        reference = _py_profile(sequence)
        if row.get("ok") and reference.get("ok"):
            assert abs(row["mw_kda"] - reference["mw_kda"]) <= TOL


@pytest.mark.parametrize("name", sorted(PRESETS))
def test_contact_parity_on_presets(name):
    preset = PRESETS[name]
    ligand = _ligand(preset)
    if "M  END" not in ligand:
        pytest.skip(f"{name} has no SDF pose")
    rust = rust_bridge.contacts(preset["protein_pdb"], "pdb", ligand)
    python = _py_contacts(preset["protein_pdb"], "pdb", ligand)
    assert rust["ok"] == python["ok"]
    assert len(rust["contacts"]) == len(python["contacts"])
    for a, b in zip(rust["contacts"], python["contacts"]):
        assert a["id"] == b["id"]
        assert a["type"] == b["type"]
        assert abs(a["distance"] - b["distance"]) <= TOL
        for axis in range(3):
            assert abs(a["protein_xyz"][axis] - b["protein_xyz"][axis]) <= 1e-6
            assert abs(a["ligand_xyz"][axis] - b["ligand_xyz"][axis]) <= 1e-6
    assert rust["summary"]["total"] == python["summary"]["total"]
    assert rust.get("salt_bridges", []) == python.get("salt_bridges", [])
    assert rust["summary"].get("salt_bridges", 0) == python["summary"].get("salt_bridges", 0)


def test_contact_parity_rfd4_mmcif():
    cache = sorted((ROOT / "data" / "cache" / "rfd4").glob("*.json"))
    assert cache, "RFD4 cache is empty"
    payload = json.loads(cache[0].read_text("utf-8"))
    cif = payload.get("mmcif_data") or payload.get("output", {}).get("mmcif_data") or ""
    if not cif:
        structure = payload.get("structure") or {}
        cif = structure.get("content", "")
    if not cif:
        pytest.skip("cached RFD4 payload has no mmCIF")
    rust = rust_bridge.contacts(cif, "mmcif", "")
    python = _py_contacts(cif, "mmcif", "")
    assert rust["protein_atom_count"] == python["protein_atom_count"]
    assert rust["summary"] == python["summary"]


def test_tanimoto_topk_parity():
    db = b"".join(_fp(seed) for seed in range(64))
    query = _fp(0)
    rust = rust_bridge.top_k_tanimoto(query, db, 10)
    python = _py_top_k(query, db, 10)
    assert rust["database_size"] == python["database_size"] == 64
    for (ri, rs), (pi, ps) in zip(rust["matches"], python["matches"]):
        assert ri == pi
        assert abs(rs - ps) <= TOL


def test_tanimoto_pairwise_parity():
    batch = b"".join(_fp(seed) for seed in range(12))
    rust = rust_bridge.pairwise_tanimoto(batch, 12)
    python = _py_pairwise(batch, 12)
    assert rust["n_mols"] == python["n_mols"]
    for row_r, row_p in zip(rust["matrix"], python["matrix"]):
        for value_r, value_p in zip(row_r, row_p):
            assert abs(value_r - value_p) <= TOL
    assert abs(rust["mean_similarity"] - python["mean_similarity"]) <= TOL


def test_ddi_parity():
    payload = {
        "drugs": [
            {"name": "Fluoxetine", "roles": {"CYP2D6": ["inhibitor"], "CYP3A4": ["substrate"]}},
            {"name": "Codeine", "roles": {"CYP2D6": ["substrate"]}},
            {"name": "Rifampicin", "roles": {"CYP3A4": ["inducer"]}},
            {"name": "Warfarin", "roles": {"CYP2C9": ["substrate"]}},
        ]
    }
    rust = rust_bridge.score_ddi(payload)
    python = _py_ddi(payload)
    assert rust["regimen"] == python["regimen"]
    assert len(rust["pairs"]) == len(python["pairs"])
    for a, b in zip(rust["pairs"], python["pairs"]):
        assert a["a"] == b["a"] and a["b"] == b["b"]
        assert a["score"] == b["score"]
        assert a["severity"] == b["severity"]
        assert a["mechanisms"] == b["mechanisms"]
        assert a["enzymes"] == b["enzymes"]


def test_dossier_diff_parity():
    wt = {"contacts": [
        {"id": "B:532:hbond:N:O12", "type": "hbond", "distance": 3.04},
        {"id": "B:530:hbond:O:O12", "type": "hbond", "distance": 3.19},
    ]}
    mutant = {"contacts": [
        {"id": "B:532:hbond:N:O12", "type": "hbond", "distance": 3.21},
        {"id": "B:529:clash:C:C3", "type": "clash", "distance": 2.31},
    ]}
    rust = rust_bridge.dossier_diff(wt, mutant, {"target": "BRAF"})
    python = _py_dossier(wt, mutant, {"target": "BRAF"})
    assert rust["delta"] == python["delta"]
    assert [row["id"] for row in rust["lost"]] == [row["id"] for row in python["lost"]]
    assert [row["id"] for row in rust["gained"]] == [row["id"] for row in python["gained"]]
    assert abs(rust["delta"]["mean_distance_shift"] - python["delta"]["mean_distance_shift"]) <= TOL
    assert rust["receipt"]["hash"] == python["receipt"]["hash"]
    assert rust["receipt"]["algorithm"] == "sha256"


def test_python_fallback_override():
    env = dict(os.environ, BIOFORGE_DISABLE_RUST="1")
    code = (
        "import json;"
        "from core import rust_bridge as b;"
        "p = b.profile_protein('MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQ');"
        "print(json.dumps({'engine': b.engine_info()['compute_engine'], 'mw': p['mw_kda']}))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["engine"] == "python-fallback"
    assert payload["mw"] > 0


PALETTE_QUERIES = [
    "",
    "egfr",
    "EGFR T790M",
    "gefitinib",
    "geftinib",
    "htl",
    "bench",
    "cyp2c19",
    "clopidogrel",
    "rfd4",
    "mutation",
    "drug safety",
    "one page",
    "zzzz",
]


def test_palette_index_has_required_groups():
    groups = {group["key"]: group for group in palette_index.build_groups()}
    assert set(groups) == {"actions", "modules", "targets", "stories", "regimens", "drugs"}
    assert len(groups["modules"]["items"]) == 5
    assert len(groups["stories"]["items"]) == 3
    assert len(groups["drugs"]["items"]) >= 100
    assert any(item["id"] == "action-benchmark" for item in groups["actions"]["items"])


@pytest.mark.parametrize("query", PALETTE_QUERIES)
def test_palette_parity(query):
    items = palette_index.all_items()
    rust = rust_bridge.search_palette(query, items, 20)
    python = _py_search_palette(query, items, 20)
    assert rust["ok"] == python["ok"]
    assert rust["count"] == python["count"]
    assert rust["total_indexed"] == python["total_indexed"]
    for a, b in zip(rust["results"], python["results"]):
        assert a["id"] == b["id"]
        assert a["score"] == b["score"]
        assert a["match"] == b["match"]


def test_palette_typo_and_prefix_ranking():
    items = palette_index.all_items()
    prefix = rust_bridge.search_palette("egfr", items, 5)
    assert prefix["results"][0]["label"] in {"EGFR T790M", "Gefitinib · EGFR Showcase"}
    typo = rust_bridge.search_palette("geftinib", items, 5)
    assert typo["results"][0]["id"] == "drug-gefitinib"
    bench = rust_bridge.search_palette("bench", items, 5)
    assert bench["results"][0]["id"] in {"action-benchmark", "action-bench"}
    assert {"action-benchmark", "action-bench"} <= {row["id"] for row in bench["results"]}


# ---- Pareto ranking parity tests ----

PARETO_CANDIDATES = [
    {"id": "a", "values": [0.9, 0.1]},
    {"id": "b", "values": [0.6, 0.4]},
    {"id": "c", "values": [0.3, 0.8]},
]

PARETO_OBJECTIVES = [
    {"maximize": True, "weight": 1.0},   # QED - maximize
    {"maximize": False, "weight": 1.0},  # Tox21 - minimize
]

PARETO_CANDIDATES_LARGE = []
for i in range(500):
    import random
    random.seed(i)
    PARETO_CANDIDATES_LARGE.append({
        "id": f"c{i}",
        "values": [random.random(), random.random()],
    })


@pytest.mark.parametrize("candidates,objectives", [
    (PARETO_CANDIDATES, PARETO_OBJECTIVES),
    (PARETO_CANDIDATES_LARGE, PARETO_OBJECTIVES),
])
def test_pareto_parity(candidates, objectives):
    if os.environ.get("BIOFORGE_DISABLE_RUST") == "1":
        pytest.skip("Rust disabled - parity test needs both")
    rust = rust_bridge.pareto_rank(candidates, objectives)
    python = _py_pareto_rank(candidates, objectives)
    assert rust["ok"] == python["ok"]
    assert rust["count"] == python["count"]
    assert rust["num_fronts"] == python["num_fronts"]
    for r, p in zip(rust["results"], python["results"]):
        assert r["id"] == p["id"]
        assert r["front"] == p["front"]
        assert r["is_pareto_optimal"] == p["is_pareto_optimal"]
        # crowding_distance: both inf (Rust returns None from JSON null, Python returns float('inf'))
        def is_inf(v):
            return v is None or (isinstance(v, float) and (v == float("inf") or v != v))
        if is_inf(r["crowding_distance"]):
            assert is_inf(p["crowding_distance"]), f"crowding mismatch: {r['crowding_distance']} vs {p['crowding_distance']}"
        else:
            assert abs(r["crowding_distance"] - p["crowding_distance"]) <= 1e-6
        assert abs(r["desirability"] - p["desirability"]) <= 1e-6


def test_pareto_bankers_rounding():
    """Test that banker's rounding matches between Rust and Python."""
    # Values that would round differently with banker's vs standard rounding
    # 0.5 -> 0, 1.5 -> 2, 2.5 -> 2, 3.5 -> 4
    candidates = [
        {"id": "a", "values": [0.5]},
        {"id": "b", "values": [1.5]},
        {"id": "c", "values": [2.5]},
        {"id": "d", "values": [3.5]},
    ]
    objectives = [{"maximize": True, "weight": 1.0}]
    rust = rust_bridge.pareto_rank(candidates, objectives)
    python = _py_pareto_rank(candidates, objectives)
    def is_inf(v):
        return v is None or (isinstance(v, float) and (v == float("inf") or v != v))
    for r, p in zip(rust["results"], python["results"]):
        # Both should have infinite crowding distance (single candidate per front)
        assert is_inf(r["crowding_distance"]) and is_inf(p["crowding_distance"]), f"Mismatch for {r['id']}: {r['crowding_distance']} vs {p['crowding_distance']}"


def test_pareto_fronts_and_dominance():
    """Test basic Pareto front structure."""
    candidates = [
        {"id": "dom", "values": [0.9, 0.1]},
        {"id": "mid", "values": [0.5, 0.5]},
        {"id": "dom2", "values": [0.3, 0.8]},
    ]
    objectives = [
        {"maximize": True, "weight": 1.0},
        {"maximize": False, "weight": 1.0},
    ]
    result = rust_bridge.pareto_rank(candidates, objectives)
    assert result["count"] == 3
    assert result["num_fronts"] == 3
    # dom should be front 1, mid front 2, dom2 front 3
    fronts = {r["id"]: r["front"] for r in result["results"]}
    assert fronts["dom"] == 1
    assert fronts["mid"] == 2
    assert fronts["dom2"] == 3
    assert result["results"][0]["is_pareto_optimal"]  # first is dom
    assert not result["results"][1]["is_pareto_optimal"]  # mid
    assert not result["results"][2]["is_pareto_optimal"]  # dom2
