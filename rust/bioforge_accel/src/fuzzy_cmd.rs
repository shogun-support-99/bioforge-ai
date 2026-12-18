use serde_json::{json, Value};

const EXACT_PREFIX: i32 = 10_000;
const WORD_PREFIX: i32 = 8_000;
const SUBSTRING: i32 = 6_000;
const SUBSEQUENCE: i32 = 4_000;
const TYPO: i32 = 2_000;
const FIELD_SUBSTRING: i32 = 1_000;
const FIELD_SUBSEQUENCE: i32 = 700;
const MAX_EDIT: usize = 96;

#[inline]
fn lower(b: u8) -> u8 {
    b.to_ascii_lowercase()
}

#[inline]
fn is_word_byte(b: u8) -> bool {
    b.is_ascii_alphanumeric()
}

fn starts_with_ci(text: &[u8], needle: &[u8]) -> bool {
    text.len() >= needle.len()
        && text[..needle.len()]
            .iter()
            .zip(needle.iter())
            .all(|(a, b)| lower(*a) == lower(*b))
}

fn find_ci(text: &[u8], needle: &[u8]) -> Option<usize> {
    if needle.is_empty() {
        return Some(0);
    }
    if text.len() < needle.len() {
        return None;
    }
    for start in 0..=(text.len() - needle.len()) {
        if text[start..start + needle.len()]
            .iter()
            .zip(needle.iter())
            .all(|(a, b)| lower(*a) == lower(*b))
        {
            return Some(start);
        }
    }
    None
}

fn subsequence_span(query: &[u8], text: &[u8]) -> Option<(usize, usize)> {
    if query.is_empty() {
        return Some((0, 0));
    }
    let mut qi = 0usize;
    let mut start = 0usize;
    let mut end = 0usize;
    for (index, byte) in text.iter().enumerate() {
        if qi < query.len() && lower(*byte) == lower(query[qi]) {
            if qi == 0 {
                start = index;
            }
            end = index;
            qi += 1;
            if qi == query.len() {
                return Some((start, end));
            }
        }
    }
    None
}

/// Optimal string alignment distance (insert, delete, substitute, adjacent transpose).
/// Stack-only: no heap allocation inside the scoring loop.
fn osa(a: &[u8], b: &[u8]) -> usize {
    if a.is_empty() {
        return b.len();
    }
    if b.is_empty() {
        return a.len();
    }
    if a.len() >= MAX_EDIT || b.len() >= MAX_EDIT {
        return usize::MAX / 2;
    }
    let mut prev2 = [0usize; MAX_EDIT];
    let mut prev = [0usize; MAX_EDIT];
    let mut curr = [0usize; MAX_EDIT];
    for i in 0..=a.len() {
        prev[i] = i;
    }
    for j in 1..=b.len() {
        curr[0] = j;
        for i in 1..=a.len() {
            let cost = if lower(a[i - 1]) == lower(b[j - 1]) { 0 } else { 1 };
            let mut best = (prev[i] + 1).min(curr[i - 1] + 1).min(prev[i - 1] + cost);
            if i > 1 && j > 1 && lower(a[i - 1]) == lower(b[j - 2]) && lower(a[i - 2]) == lower(b[j - 1]) {
                best = best.min(prev2[i - 2] + 1);
            }
            curr[i] = best;
        }
        prev2 = prev;
        prev = curr;
    }
    prev[a.len()]
}

fn word_prefix_position(text: &[u8], query: &[u8]) -> Option<usize> {
    for index in 0..text.len() {
        if index == 0 || !is_word_byte(text[index - 1]) {
            if starts_with_ci(&text[index..], query) {
                return Some(index);
            }
        }
    }
    None
}

fn score_label(query: &[u8], label: &[u8]) -> Option<(i32, &'static str)> {
    if query.is_empty() {
        return Some((0, "index"));
    }
    if starts_with_ci(label, query) {
        return Some((EXACT_PREFIX - label.len() as i32, "prefix"));
    }
    if let Some(position) = word_prefix_position(label, query) {
        return Some((WORD_PREFIX - position as i32, "word-prefix"));
    }
    if let Some(position) = find_ci(label, query) {
        return Some((
            SUBSTRING - position as i32 * 10 - (label.len() - query.len()) as i32,
            "substring",
        ));
    }
    if let Some((start, end)) = subsequence_span(query, label) {
        let spread = (end - start + 1) - query.len();
        let boundary = start == 0 || !is_word_byte(label[start - 1]);
        let score = SUBSEQUENCE + if boundary { 120 } else { 0 } - spread as i32 * 4;
        return Some((score.max(SUBSEQUENCE - 300), "subsequence"));
    }
    if query.len() >= 3 {
        let max_distance = (query.len() / 3).max(1);
        let mut best = usize::MAX;
        let mut best_position = 0usize;
        let mut index = 0usize;
        while index < label.len() {
            while index < label.len() && !is_word_byte(label[index]) {
                index += 1;
            }
            let start = index;
            while index < label.len() && is_word_byte(label[index]) {
                index += 1;
            }
            let word = &label[start..index];
            if word.len() >= 2 {
                let take = word.len().min(query.len() + max_distance);
                let distance = osa(query, &word[..take]);
                if distance < best {
                    best = distance;
                    best_position = start;
                }
            }
        }
        if best <= max_distance {
            return Some((
                TYPO - best as i32 * 250 - best_position as i32 / 4,
                "typo",
            ));
        }
    }
    None
}

fn score_field(query: &[u8], field: &[u8]) -> Option<(i32, &'static str)> {
    if query.is_empty() {
        return Some((0, "index"));
    }
    if let Some(position) = find_ci(field, query) {
        return Some((FIELD_SUBSTRING - position as i32 * 2, "field-substring"));
    }
    if let Some((start, end)) = subsequence_span(query, field) {
        let spread = (end - start + 1) - query.len();
        let boundary = start == 0 || !is_word_byte(field[start - 1]);
        let score = FIELD_SUBSEQUENCE + if boundary { 60 } else { 0 } - spread as i32 * 2;
        return Some((score.max(400), "field-subsequence"));
    }
    None
}

fn item_label(item: &Value) -> &str {
    item.get("label").and_then(Value::as_str).unwrap_or("")
}

fn item_search(item: &Value) -> &str {
    item.get("search")
        .and_then(Value::as_str)
        .or_else(|| item.get("label").and_then(Value::as_str))
        .unwrap_or("")
}

fn item_id(item: &Value) -> &str {
    item.get("id").and_then(Value::as_str).unwrap_or("")
}

pub fn search(query: &str, items_json: &str, limit: usize) -> Result<String, String> {
    let parsed: Value = serde_json::from_str(items_json)
        .map_err(|error| format!("palette items JSON is invalid: {error}"))?;
    let items: Vec<&Value> = match &parsed {
        Value::Array(rows) => rows.iter().collect(),
        Value::Object(object) => object
            .get("items")
            .and_then(Value::as_array)
            .map(|rows| rows.iter().collect())
            .ok_or_else(|| "palette items JSON must be an array or {items:[...]}".to_string())?,
        _ => return Err("palette items JSON must be an array or {items:[...]}".to_string()),
    };
    let limit = limit.clamp(1, 100);
    let trimmed = query.trim();
    let folded = trimmed.to_ascii_lowercase();
    let needle = folded.as_bytes();

    let mut scored: Vec<(i32, &'static str, &str, &str, &Value)> = Vec::with_capacity(items.len());
    for item in &items {
        if needle.is_empty() {
            scored.push((0, "index", "", item_id(item), item));
            continue;
        }
        let label = item_label(item);
        let search_text = item_search(item);
        let outcome = score_label(needle, label.as_bytes())
            .or_else(|| score_field(needle, search_text.as_bytes()));
        if let Some((score, kind)) = outcome {
            scored.push((score, kind, label, item_id(item), item));
        }
    }

    if !needle.is_empty() {
        scored.sort_by(|a, b| {
            b.0.cmp(&a.0)
                .then_with(|| a.2.as_bytes().cmp(b.2.as_bytes()))
                .then_with(|| a.3.cmp(b.3))
        });
    }

    let results: Vec<Value> = scored
        .into_iter()
        .take(limit)
        .map(|(score, kind, _label, _id, item)| {
            let mut row = item.clone();
            if let Value::Object(object) = &mut row {
                object.insert("score".into(), json!(score));
                object.insert("match".into(), json!(kind));
            }
            row
        })
        .collect();

    Ok(json!({
        "ok": true,
        "query": query,
        "results": results,
        "count": results.len(),
        "total_indexed": items.len(),
    })
    .to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn items() -> String {
        json!([
            {"id": "m1", "label": "Hit-to-Lead Lab", "search": "hit-to-lead lab screening egfr"},
            {"id": "m2", "label": "Mutation 3D", "search": "mutation 3d pdb contacts egfr t790m"},
            {"id": "d1", "label": "Gefitinib", "search": "gefitinib egfr inhibitor fda"},
            {"id": "a1", "label": "Run Rust Live Benchmark", "search": "run rust live benchmark performance"},
            {"id": "s1", "label": "Clopidogrel + PPI", "search": "clopidogrel ppi cyp2c19 regimen"}
        ])
        .to_string()
    }

    fn parse(query: &str, limit: usize) -> Value {
        serde_json::from_str(&search(query, &items(), limit).unwrap()).unwrap()
    }

    #[test]
    fn exact_prefix_ranks_first() {
        let value = parse("gefit", 5);
        assert_eq!(value["results"][0]["id"], "d1");
        assert_eq!(value["results"][0]["match"], "prefix");
    }

    #[test]
    fn word_prefix_and_subsequence_match() {
        let value = parse("bench", 5);
        assert_eq!(value["results"][0]["id"], "a1");
        assert_eq!(value["results"][0]["match"], "word-prefix");
        let sub = parse("htl", 5);
        assert_eq!(sub["results"][0]["id"], "m1");
        assert_eq!(sub["results"][0]["match"], "subsequence");
    }

    #[test]
    fn typo_tolerant_matches_gefitinib() {
        let value = parse("geifitinib", 5);
        assert_eq!(value["results"][0]["id"], "d1");
        assert_eq!(value["results"][0]["match"], "typo");
    }

    #[test]
    fn field_search_matches_subtitle() {
        let value = parse("cyp2c19", 5);
        assert_eq!(value["results"][0]["id"], "s1");
    }

    #[test]
    fn limit_and_empty_query_are_stable() {
        let value = parse("", 3);
        assert_eq!(value["results"].as_array().unwrap().len(), 3);
        assert_eq!(value["results"][0]["id"], "m1");
        let capped = parse("e", 2);
        assert_eq!(capped["results"].as_array().unwrap().len(), 2);
    }
}
