use serde_json::{json, Value};

#[derive(Debug, Clone, Copy)]
pub struct Objective {
    pub maximize: bool,
    pub weight: f64,
}

#[derive(Debug, Clone)]
pub struct Candidate {
    pub id: String,
    pub values: Vec<f64>,
}

#[derive(Debug, Clone)]
pub struct ParetoConfig {
    pub objectives: Vec<Objective>,
}

impl ParetoConfig {
    pub fn new(objectives: Vec<Objective>) -> Self {
        Self { objectives }
    }
    pub fn num_objectives(&self) -> usize {
        self.objectives.len()
    }
}

fn dominates(a: &[f64], b: &[f64], config: &ParetoConfig) -> bool {
    let mut strictly_better = false;
    for (i, obj) in config.objectives.iter().enumerate() {
        let av = a[i];
        let bv = b[i];
        if obj.maximize {
            if av < bv { return false; }
            if av > bv { strictly_better = true; }
        } else {
            if av > bv { return false; }
            if av < bv { strictly_better = true; }
        }
    }
    strictly_better
}

fn fast_non_dominated_sort(candidates: &[Candidate], config: &ParetoConfig) -> Vec<Vec<usize>> {
    let n = candidates.len();
    if n == 0 { return vec![]; }
    let mut domination_count = vec![0usize; n];
    let mut dominated_sets: Vec<Vec<usize>> = vec![vec![]; n];
    let mut fronts = Vec::new();
    for i in 0..n {
        for j in 0..n {
            if i == j { continue; }
            if dominates(&candidates[i].values, &candidates[j].values, config) {
                dominated_sets[i].push(j);
            } else if dominates(&candidates[j].values, &candidates[i].values, config) {
                domination_count[i] += 1;
            }
        }
    }
    let mut current_front: Vec<usize> = (0..n).filter(|&i| domination_count[i] == 0).collect();
    fronts.push(current_front.clone());
    while !current_front.is_empty() {
        let mut next_front = Vec::new();
        for &i in &current_front {
            for &j in &dominated_sets[i] {
                domination_count[j] -= 1;
                if domination_count[j] == 0 { next_front.push(j); }
            }
        }
        if !next_front.is_empty() { fronts.push(next_front.clone()); }
        current_front = next_front;
    }
    fronts
}

fn crowding_distance(front: &[usize], candidates: &[Candidate], config: &ParetoConfig) -> Vec<f64> {
    let m = config.num_objectives();
    let n = front.len();
    if n == 0 { return vec![]; }
    if n <= 2 { return vec![f64::INFINITY; n]; }
    let mut distances = vec![0.0f64; n];
    for obj_idx in 0..m {
        let mut sorted_indices: Vec<usize> = (0..n).collect();
        sorted_indices.sort_by(|&a, &b| {
            let va = candidates[front[a]].values[obj_idx];
            let vb = candidates[front[b]].values[obj_idx];
            if config.objectives[obj_idx].maximize {
                vb.partial_cmp(&va).unwrap()
            } else {
                va.partial_cmp(&vb).unwrap()
            }
        });
        distances[sorted_indices[0]] = f64::INFINITY;
        distances[sorted_indices[n - 1]] = f64::INFINITY;
        let min_val = candidates[front[sorted_indices[0]]].values[obj_idx];
        let max_val = candidates[front[sorted_indices[n - 1]]].values[obj_idx];
        let range = max_val - min_val;
        if range == 0.0 { continue; }
        for k in 1..(n - 1) {
            let prev_idx = sorted_indices[k - 1];
            let next_idx = sorted_indices[k + 1];
            let curr_idx = sorted_indices[k];
            let prev_val = candidates[front[prev_idx]].values[obj_idx];
            let next_val = candidates[front[next_idx]].values[obj_idx];
            let diff = (next_val - prev_val).abs();
            distances[curr_idx] += diff / range;
        }
    }
    for d in &mut distances {
        if d.is_finite() { *d = d.round_ties_even(); }
    }
    distances
}

fn normalize_values(candidates: &[Candidate], config: &ParetoConfig) -> Vec<Vec<f64>> {
    let m = config.num_objectives();
    let n = candidates.len();
    if n == 0 { return vec![]; }
    let mut mins = vec![f64::INFINITY; m];
    let mut maxs = vec![f64::NEG_INFINITY; m];
    for c in candidates {
        for (i, &v) in c.values.iter().enumerate() {
            if v < mins[i] { mins[i] = v; }
            if v > maxs[i] { maxs[i] = v; }
        }
    }
    let mut normalized = vec![vec![0.0; m]; n];
    for (c_idx, c) in candidates.iter().enumerate() {
        for i in 0..m {
            let range = maxs[i] - mins[i];
            if range == 0.0 {
                normalized[c_idx][i] = 0.5;
            } else if config.objectives[i].maximize {
                normalized[c_idx][i] = (c.values[i] - mins[i]) / range;
            } else {
                normalized[c_idx][i] = (maxs[i] - c.values[i]) / range;
            }
        }
    }
    normalized
}

fn compute_desirability(normalized: &[Vec<f64>], config: &ParetoConfig) -> Vec<f64> {
    let mut weights = config.objectives.iter().map(|o| o.weight).collect::<Vec<_>>();
    let weight_sum: f64 = weights.iter().sum();
    if weight_sum > 0.0 {
        for w in &mut weights { *w /= weight_sum; }
    }
    normalized.iter().map(|vals| {
        let mut log_sum = 0.0;
        for (v, w) in vals.iter().zip(weights.iter()) {
            let clamped = v.max(1e-12);
            log_sum += w * clamped.ln();
        }
        log_sum.exp().round_ties_even()
    }).collect()
}

pub fn pareto_rank(
    candidates_json: &str,
    objectives_json: &str,
) -> Result<String, String> {
    let candidates_val: Value = serde_json::from_str(candidates_json)
        .map_err(|e| format!("invalid candidates JSON: {e}"))?;
    let candidates_arr = candidates_val.as_array().ok_or("candidates must be an array")?;
    let mut candidates = Vec::new();
    for c in candidates_arr {
        let id = c.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string();
        let values = c.get("values").and_then(|v| v.as_array())
            .map(|arr| arr.iter().filter_map(|v| v.as_f64()).collect::<Vec<_>>())
            .unwrap_or_default();
        if !id.is_empty() && !values.is_empty() {
            candidates.push(Candidate { id, values });
        }
    }
    let objectives_val: Value = serde_json::from_str(objectives_json)
        .map_err(|e| format!("invalid objectives JSON: {e}"))?;
    let objectives_arr = objectives_val.as_array().ok_or("objectives must be an array")?;
    let mut objectives = Vec::new();
    for o in objectives_arr {
        let maximize = o.get("maximize").and_then(|v| v.as_bool()).unwrap_or(false);
        let weight = o.get("weight").and_then(|v| v.as_f64()).unwrap_or(1.0);
        objectives.push(Objective { maximize, weight });
    }
    if objectives.is_empty() || candidates.is_empty() {
        return Ok(json!({"ok": true, "results": [], "count": candidates.len()}).to_string());
    }
    let config = ParetoConfig::new(objectives);
    let fronts = fast_non_dominated_sort(&candidates, &config);
    let mut crowding_by_idx = vec![0.0f64; candidates.len()];
    for front in &fronts {
        let distances = crowding_distance(front, &candidates, &config);
        for (local_idx, &global_idx) in front.iter().enumerate() {
            crowding_by_idx[global_idx] = distances[local_idx];
        }
    }
    let normalized = normalize_values(&candidates, &config);
    let desirabilities = compute_desirability(&normalized, &config);
    let mut results = Vec::new();
    for (front_idx, front) in fronts.iter().enumerate() {
        let front_num = front_idx + 1;
        for &global_idx in front {
            let c = &candidates[global_idx];
            results.push(json!({
                "id": c.id,
                "front": front_num,
                "crowding_distance": crowding_by_idx[global_idx],
                "desirability": desirabilities[global_idx],
                "is_pareto_optimal": front_num == 1,
                "values": c.values,
            }));
        }
    }
    Ok(json!({"ok": true, "results": results, "count": results.len(), "num_fronts": fronts.len()}).to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn candidates_json(candidates: &[(&str, &[f64])]) -> String {
        json!(candidates.iter().map(|(id, vals)| json!({"id": id, "values": vals})).collect::<Vec<_>>()).to_string()
    }
    fn objectives_json(objectives: &[(bool, f64)]) -> String {
        json!(objectives.iter().map(|(max, w)| json!({"maximize": max, "weight": w})).collect::<Vec<_>>()).to_string()
    }

    #[test] fn test_empty_input() {
        let result = pareto_rank("[]", &objectives_json(&[(true, 1.0)])).unwrap();
        let v: Value = serde_json::from_str(&result).unwrap();
        assert_eq!(v["count"], 0); assert_eq!(v["results"].as_array().unwrap().len(), 0);
    }
    #[test] fn test_single_candidate() {
        let cand = candidates_json(&[("a", &[0.8, 0.3])]);
        let obj = objectives_json(&[(true, 1.0), (false, 1.0)]);
        let result = pareto_rank(&cand, &obj).unwrap();
        let v: Value = serde_json::from_str(&result).unwrap();
        assert_eq!(v["count"], 1);
        let r = &v["results"][0];
        assert_eq!(r["front"], 1);
        assert!(r["is_pareto_optimal"].as_bool().unwrap());
        // JSON serializes infinity as null
        assert!(r["crowding_distance"].is_null());
    }
    #[test] fn test_ties_same_values() {
        let cand = candidates_json(&[("a", &[0.8, 0.3]), ("b", &[0.8, 0.3])]);
        let obj = objectives_json(&[(true, 1.0), (false, 1.0)]);
        let result = pareto_rank(&cand, &obj).unwrap();
        let v: Value = serde_json::from_str(&result).unwrap();
        assert_eq!(v["count"], 2);
        for r in v["results"].as_array().unwrap() {
            assert_eq!(r["front"], 1); assert!(r["is_pareto_optimal"].as_bool().unwrap());
        }
    }
    #[test] fn test_clear_dominance() {
        let cand = candidates_json(&[("a", &[0.9, 0.1]), ("b", &[0.5, 0.5])]);
        let obj = objectives_json(&[(true, 1.0), (false, 1.0)]);
        let result = pareto_rank(&cand, &obj).unwrap();
        let v: Value = serde_json::from_str(&result).unwrap();
        assert_eq!(v["count"], 2);
        let a_res = v["results"].as_array().unwrap().iter().find(|r| r["id"] == "a").unwrap();
        let b_res = v["results"].as_array().unwrap().iter().find(|r| r["id"] == "b").unwrap();
        assert_eq!(a_res["front"], 1); assert!(a_res["is_pareto_optimal"].as_bool().unwrap());
        assert_eq!(b_res["front"], 2); assert!(!b_res["is_pareto_optimal"].as_bool().unwrap());
    }
    #[test] fn test_non_dominated_front_two() {
        let cand = candidates_json(&[("a", &[0.9, 0.8]), ("b", &[0.3, 0.1])]);
        let obj = objectives_json(&[(true, 1.0), (false, 1.0)]);
        let result = pareto_rank(&cand, &obj).unwrap();
        let v: Value = serde_json::from_str(&result).unwrap();
        assert_eq!(v["count"], 2);
        for r in v["results"].as_array().unwrap() {
            assert_eq!(r["front"], 1); assert!(r["is_pareto_optimal"].as_bool().unwrap());
        }
    }
    #[test] fn test_three_fronts() {
        let cand = candidates_json(&[("a", &[0.9, 0.1]), ("b", &[0.6, 0.4]), ("c", &[0.3, 0.8])]);
        let obj = objectives_json(&[(true, 1.0), (false, 1.0)]);
        let result = pareto_rank(&cand, &obj).unwrap();
        let v: Value = serde_json::from_str(&result).unwrap();
        assert_eq!(v["count"], 3);
        let fronts: Vec<_> = v["results"].as_array().unwrap().iter().map(|r| (r["id"].as_str().unwrap(), r["front"].as_u64().unwrap())).collect();
        assert_eq!(fronts, vec![("a", 1), ("b", 2), ("c", 3)]);
    }
    #[test] fn test_crowding_distance_boundary_infinite() {
        let cand = candidates_json(&[("a", &[0.9, 0.1]), ("b", &[0.5, 0.5]), ("c", &[0.1, 0.9])]);
        let obj = objectives_json(&[(true, 1.0), (false, 1.0)]);
        let result = pareto_rank(&cand, &obj).unwrap();
        let v: Value = serde_json::from_str(&result).unwrap();
        let a = v["results"].as_array().unwrap().iter().find(|r| r["id"] == "a").unwrap();
        let c = v["results"].as_array().unwrap().iter().find(|r| r["id"] == "c").unwrap();
        // JSON serializes infinity as null
        assert!(a["crowding_distance"].is_null());
        assert!(c["crowding_distance"].is_null());
    }
    #[test] fn test_large_batch_2000() {
        use std::collections::hash_map::DefaultHasher;
        use std::hash::{Hash, Hasher};
        let mut candidates = Vec::new();
        for i in 0..2000 {
            let mut hasher = DefaultHasher::new(); (i as u64).hash(&mut hasher);
            let qed = (hasher.finish() % 10000) as f64 / 10000.0;
            let mut hasher2 = DefaultHasher::new(); (i as u64 * 31).hash(&mut hasher2);
            let tox = (hasher2.finish() % 10000) as f64 / 10000.0;
            candidates.push((format!("c{}", i), vec![qed, tox]));
        }
        let cand = candidates_json(&candidates.iter().map(|(id, v)| (id.as_str(), v.as_slice())).collect::<Vec<_>>());
        let obj = objectives_json(&[(true, 1.0), (false, 1.0)]);
        let result = pareto_rank(&cand, &obj).unwrap();
        let v: Value = serde_json::from_str(&result).unwrap();
        assert_eq!(v["count"], 2000);
        let pareto_count = v["results"].as_array().unwrap().iter().filter(|r| r["is_pareto_optimal"].as_bool().unwrap()).count();
        assert!(pareto_count > 0); assert!(v["num_fronts"].as_u64().unwrap() >= 1);
    }
    #[test] fn test_weighted_desirability() {
        let cand = candidates_json(&[("a", &[1.0, 0.0]), ("b", &[0.0, 1.0])]);
        let obj = objectives_json(&[(true, 10.0), (false, 1.0)]);
        let result = pareto_rank(&cand, &obj).unwrap();
        let v: Value = serde_json::from_str(&result).unwrap();
        let a = v["results"].as_array().unwrap().iter().find(|r| r["id"] == "a").unwrap();
        let b = v["results"].as_array().unwrap().iter().find(|r| r["id"] == "b").unwrap();
        assert!(a["desirability"].as_f64().unwrap() > b["desirability"].as_f64().unwrap());
    }
    #[test] fn test_bankers_rounding_parity() {
        assert_eq!(0.5_f64.round_ties_even(), 0.0);
        assert_eq!(1.5_f64.round_ties_even(), 2.0);
        assert_eq!(2.5_f64.round_ties_even(), 2.0);
        assert_eq!((-0.5_f64).round_ties_even(), -0.0);
        assert_eq!((-1.5_f64).round_ties_even(), -2.0);
    }
}
