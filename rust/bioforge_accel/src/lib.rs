mod contacts;
mod pareto_rank;
mod ddi_graph;
mod dossier_stats;
mod fuzzy_cmd;
mod protparam;
mod tanimoto;

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyModule;
use serde_json::json;

#[pyfunction]
fn engine_info_rs() -> String {
    json!({
        "engine": "rust-pyo3",
        "crate": "bioforge_accel",
        "version": env!("CARGO_PKG_VERSION"),
        "kernels": ["contacts", "protparam", "tanimoto", "ddi_graph", "dossier_stats", "fuzzy_cmd", "pareto_rank"],
        "rayon_threads": rayon::current_num_threads(),
        "profile": "release · opt-level=3 · lto=thin",
    })
    .to_string()
}

#[pyfunction]
fn compute_contacts_rs(py: Python<'_>, structure_text: String, fmt: String, ligand: String) -> PyResult<String> {
    py.allow_threads(|| contacts::compute(&structure_text, &fmt, &ligand))
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn profile_protein_rs(py: Python<'_>, sequence: String) -> PyResult<String> {
    py.allow_threads(|| protparam::profile(&sequence))
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn profile_protein_batch_rs(py: Python<'_>, sequences: Vec<String>) -> PyResult<String> {
    let out = py.allow_threads(|| {
        let rows: Vec<serde_json::Value> = sequences
            .iter()
            .map(|seq| protparam::profile(seq).ok().and_then(|text| serde_json::from_str(&text).ok()).unwrap_or_else(|| json!({"ok": false})))
            .collect();
        json!({"ok": true, "results": rows}).to_string()
    });
    Ok(out)
}

#[pyfunction]
fn top_k_tanimoto_rs(py: Python<'_>, query_fp: Vec<u8>, db_fps: Vec<u8>, k: usize) -> PyResult<String> {
    py.allow_threads(|| tanimoto::top_k(&query_fp, &db_fps, k))
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn pairwise_tanimoto_rs(py: Python<'_>, batch_fps: Vec<u8>, n_mols: usize) -> PyResult<String> {
    py.allow_threads(|| tanimoto::pairwise(&batch_fps, n_mols))
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn score_ddi_matrix_rs(py: Python<'_>, drug_roles_json: String) -> PyResult<String> {
    py.allow_threads(|| ddi_graph::score(&drug_roles_json))
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn build_dossier_diff_rs(
    py: Python<'_>,
    wt_json: String,
    mut_json: String,
    meta_json: String,
) -> PyResult<String> {
    py.allow_threads(|| dossier_stats::build(&wt_json, &mut_json, &meta_json))
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn search_palette_rs(py: Python<'_>, query: String, items_json: String, limit: usize) -> PyResult<String> {
    py.allow_threads(|| fuzzy_cmd::search(&query, &items_json, limit))
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn pareto_rank_rs(py: Python<'_>, candidates_json: String, objectives_json: String) -> PyResult<String> {
    py.allow_threads(|| pareto_rank::pareto_rank(&candidates_json, &objectives_json))
        .map_err(PyValueError::new_err)
}

#[pymodule]
fn bioforge_accel(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    m.add_function(wrap_pyfunction!(engine_info_rs, m)?)?;
    m.add_function(wrap_pyfunction!(compute_contacts_rs, m)?)?;
    m.add_function(wrap_pyfunction!(profile_protein_rs, m)?)?;
    m.add_function(wrap_pyfunction!(profile_protein_batch_rs, m)?)?;
    m.add_function(wrap_pyfunction!(top_k_tanimoto_rs, m)?)?;
    m.add_function(wrap_pyfunction!(pairwise_tanimoto_rs, m)?)?;
    m.add_function(wrap_pyfunction!(score_ddi_matrix_rs, m)?)?;
    m.add_function(wrap_pyfunction!(build_dossier_diff_rs, m)?)?;
    m.add_function(wrap_pyfunction!(search_palette_rs, m)?)?;
    m.add_function(wrap_pyfunction!(pareto_rank_rs, m)?)?;
    Ok(())
}
