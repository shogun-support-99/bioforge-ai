use serde_json::{json, Value};
use std::collections::BTreeSet;

fn roles(drug: &Value, enzyme: &str) -> Vec<String> {
    drug.get("roles")
        .and_then(|value| value.get(enzyme))
        .and_then(|value| value.as_array())
        .map(|items| items.iter().filter_map(|item| item.as_str().map(|v| v.to_lowercase())).collect())
        .unwrap_or_default()
}

fn role_score(a: &[String], b: &[String], enzyme: &str) -> (u32, Vec<String>, String) {
    let has = |set: &[String], needle: &str| set.iter().any(|value| value == needle);
    let a_inhib = has(a, "inhibitor") || has(a, "strong_inhibitor") || has(a, "moderate_inhibitor");
    let b_inhib = has(b, "inhibitor") || has(b, "strong_inhibitor") || has(b, "moderate_inhibitor");
    let a_sub = has(a, "substrate");
    let b_sub = has(b, "substrate");
    let a_ind = has(a, "inducer");
    let b_ind = has(b, "inducer");
    if (a_inhib && b_sub) || (b_inhib && a_sub) {
        (3, vec![enzyme.to_string()], format!("{} inhibition raises the other drug's exposure", enzyme))
    } else if (a_ind && b_sub) || (b_ind && a_sub) {
        (3, vec![enzyme.to_string()], format!("{} induction lowers the other drug's exposure", enzyme))
    } else if a_inhib && b_inhib {
        (2, vec![enzyme.to_string()], format!("additive {} inhibition", enzyme))
    } else if a_sub && b_sub {
        (1, vec![enzyme.to_string()], format!("competing {} substrates", enzyme))
    } else if a_ind && b_ind {
        (1, vec![enzyme.to_string()], format!("additive {} induction", enzyme))
    } else {
        (0, vec![], String::new())
    }
}

fn tier(score: u32) -> &'static str {
    if score >= 3 { "major" } else if score >= 1 { "moderate" } else { "low" }
}

pub fn score(input: &str) -> Result<String, String> {
    let payload: Value = serde_json::from_str(input).map_err(|e| format!("invalid DDI JSON: {e}"))?;
    let drugs = payload
        .get("drugs")
        .and_then(|value| value.as_array())
        .ok_or_else(|| "DDI payload requires a drugs array".to_string())?;
    let enzymes = payload
        .get("enzymes")
        .and_then(|value| value.as_array())
        .map(|items| items.iter().filter_map(|item| item.as_str().map(|v| v.to_string())).collect::<Vec<_>>())
        .unwrap_or_else(|| vec!["CYP1A2".into(), "CYP2C9".into(), "CYP2C19".into(), "CYP2D6".into(), "CYP3A4".into()]);
    if drugs.len() < 2 || drugs.len() > 6 {
        return Err("DDI scoring supports 2-6 drugs".into());
    }
    let mut pairs = Vec::new();
    let mut regimen_score = 0u32;
    for i in 0..drugs.len() {
        for j in (i + 1)..drugs.len() {
            let mut score = 0u32;
            let mut mechanisms = BTreeSet::new();
            let mut enzymes_hit = BTreeSet::new();
            for enzyme in &enzymes {
                let (value, hit, label) = role_score(&roles(&drugs[i], enzyme), &roles(&drugs[j], enzyme), enzyme);
                score += value;
                if !hit.is_empty() {
                    enzymes_hit.insert(enzyme.clone());
                    if !label.is_empty() {
                        mechanisms.insert(label);
                    }
                }
            }
            let name_i = drugs[i].get("name").and_then(|v| v.as_str()).unwrap_or("drug");
            let name_j = drugs[j].get("name").and_then(|v| v.as_str()).unwrap_or("drug");
            regimen_score = regimen_score.max(score);
            pairs.push(json!({
                "a": name_i,
                "b": name_j,
                "score": score,
                "severity": tier(score),
                "mechanisms": mechanisms.into_iter().collect::<Vec<_>>(),
                "enzymes": enzymes_hit.into_iter().collect::<Vec<_>>(),
            }));
        }
    }
    Ok(json!({
        "ok": true,
        "pairs": pairs,
        "regimen": {
            "drug_count": drugs.len(),
            "score": regimen_score,
            "severity": tier(regimen_score),
        },
    })
    .to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn inhibitor_substrate_is_major() {
        let value: Value = serde_json::from_str(&score(r#"{"drugs":[
            {"name":"A","roles":{"CYP2C19":["inhibitor"]}},
            {"name":"B","roles":{"CYP2C19":["substrate"]}}
        ]}"#).unwrap()).unwrap();
        assert_eq!(value["pairs"][0]["severity"], "major");
    }
}
