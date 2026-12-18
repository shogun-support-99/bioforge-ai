use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};

fn canonical(value: &Value) -> String {
    match value {
        Value::Object(map) => {
            let mut keys: Vec<&String> = map.keys().collect();
            keys.sort();
            let parts: Vec<String> = keys
                .iter()
                .map(|key| format!("{}:{}", serde_json::to_string(key).unwrap_or_default(), canonical(&map[*key])))
                .collect();
            format!("{{{}}}", parts.join(","))
        }
        Value::Array(items) => format!(
            "[{}]",
            items.iter().map(canonical).collect::<Vec<_>>().join(",")
        ),
        other => serde_json::to_string(other).unwrap_or_default(),
    }
}

fn contacts(value: &Value) -> Vec<Value> {
    value
        .get("contacts")
        .and_then(|v| v.as_array())
        .cloned()
        .unwrap_or_default()
}

fn key(row: &Value) -> String {
    if let Some(id) = row.get("id").and_then(|v| v.as_str()) {
        return id.to_string();
    }
    format!(
        "{}:{}:{}",
        row.get("chain").and_then(|v| v.as_str()).unwrap_or(""),
        row.get("resi").and_then(|v| v.as_i64()).unwrap_or(0),
        row.get("type").and_then(|v| v.as_str()).unwrap_or(""),
    )
}

pub fn build(wt_json: &str, mut_json: &str, meta_json: &str) -> Result<String, String> {
    let wt: Value = serde_json::from_str(wt_json).map_err(|e| format!("invalid WT JSON: {e}"))?;
    let mutant: Value = serde_json::from_str(mut_json).map_err(|e| format!("invalid mutant JSON: {e}"))?;
    let meta: Value = serde_json::from_str(meta_json).unwrap_or_else(|_| json!({}));
    let wt_rows = contacts(&wt);
    let mut_rows = contacts(&mutant);
    let wt_map: Map<String, Value> = wt_rows
        .iter()
        .map(|row| (key(row), row.clone()))
        .collect();
    let mut_map: Map<String, Value> = mut_rows
        .iter()
        .map(|row| (key(row), row.clone()))
        .collect();
    let lost: Vec<Value> = wt_rows
        .iter()
        .filter(|row| !mut_map.contains_key(&key(row)))
        .cloned()
        .collect();
    let gained: Vec<Value> = mut_rows
        .iter()
        .filter(|row| !wt_map.contains_key(&key(row)))
        .cloned()
        .collect();
    let common: Vec<(&String, &Value)> = wt_map
        .iter()
        .filter(|(k, _)| mut_map.contains_key(*k))
        .collect();
    let mut shifts: Vec<f64> = Vec::new();
    for (k, wt_row) in &common {
        let mut_row = &mut_map[*k];
        let a = wt_row.get("distance").and_then(|v| v.as_f64()).unwrap_or(0.0);
        let b = mut_row.get("distance").and_then(|v| v.as_f64()).unwrap_or(0.0);
        shifts.push((b - a) * 1e6 / 1e6);
    }
    let mean_shift = if shifts.is_empty() {
        0.0
    } else {
        (shifts.iter().sum::<f64>() / shifts.len() as f64 * 1e6).round_ties_even() / 1e6
    };
    let lost_hbonds = lost.iter().filter(|row| row.get("type").and_then(|v| v.as_str()) == Some("hbond")).count();
    let gained_clashes = gained.iter().filter(|row| row.get("type").and_then(|v| v.as_str()) == Some("clash")).count();

    let input = json!({
        "wt": canonical(&wt),
        "mutant": canonical(&mutant),
        "meta": canonical(&meta),
    });
    let mut hasher = Sha256::new();
    hasher.update(canonical(&input).as_bytes());
    let digest = hasher.finalize();
    let hash = digest.iter().map(|byte| format!("{:02x}", byte)).collect::<String>();

    Ok(json!({
        "ok": true,
        "lost": lost,
        "gained": gained,
        "delta": {
            "lost_contacts": lost.len(),
            "gained_contacts": gained.len(),
            "lost_hbonds": lost_hbonds,
            "gained_clashes": gained_clashes,
            "common_contacts": common.len(),
            "mean_distance_shift": mean_shift,
        },
        "receipt": {
            "algorithm": "sha256",
            "hash": format!("sha256:{}", hash),
            "bytes": canonical(&input).len(),
        },
    })
    .to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn receipt_is_stable_and_detects_diffs() {
        let wt = r#"{"contacts":[{"id":"A:1:hbond:N:O1","type":"hbond","distance":3.0}]}"#;
        let mutant = r#"{"contacts":[{"id":"A:1:clash:N:O1","type":"clash","distance":2.1}]}"#;
        let a: Value = serde_json::from_str(&build(wt, mutant, "{}").unwrap()).unwrap();
        let b: Value = serde_json::from_str(&build(wt, mutant, "{}").unwrap()).unwrap();
        assert_eq!(a["receipt"]["hash"], b["receipt"]["hash"]);
        assert_eq!(a["delta"]["lost_hbonds"], 1);
        assert_eq!(a["delta"]["gained_clashes"], 1);
    }
}
