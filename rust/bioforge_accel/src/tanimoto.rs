use rayon::prelude::*;
use serde_json::json;

const BYTES_PER_FP: usize = 256;
const WORDS: usize = 32;

fn words(fp: &[u8]) -> [u64; WORDS] {
    let mut out = [0u64; WORDS];
    for (index, chunk) in fp.chunks_exact(8).take(WORDS).enumerate() {
        let mut buf = [0u8; 8];
        buf.copy_from_slice(chunk);
        out[index] = u64::from_le_bytes(buf);
    }
    out
}

#[inline]
fn similarity(a: &[u64; WORDS], b: &[u64; WORDS]) -> f64 {
    let mut intersection = 0u32;
    let mut union = 0u32;
    for index in 0..WORDS {
        intersection += (a[index] & b[index]).count_ones();
        union += (a[index] | b[index]).count_ones();
    }
    if union == 0 { 0.0 } else { intersection as f64 / union as f64 }
}

pub fn top_k(query_fp: &[u8], db_fps: &[u8], k: usize) -> Result<String, String> {
    if query_fp.len() < BYTES_PER_FP {
        return Err("query fingerprint must be 256 bytes (2048 bits)".into());
    }
    let count = db_fps.len() / BYTES_PER_FP;
    if count == 0 {
        return Err("database fingerprints are empty".into());
    }
    let query = words(query_fp);
    let mut scored: Vec<(usize, f64)> = (0..count)
        .into_par_iter()
        .map(|index| {
            let start = index * BYTES_PER_FP;
            (index, similarity(&query, &words(&db_fps[start..start + BYTES_PER_FP])))
        })
        .collect();
    scored.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap_or(std::cmp::Ordering::Equal).then(a.0.cmp(&b.0)));
    scored.truncate(k.max(1).min(count));
    let rows: Vec<_> = scored
        .into_iter()
        .map(|(index, score)| json!([index, score]))
        .collect();
    Ok(json!({"ok": true, "matches": rows, "database_size": count}).to_string())
}

pub fn pairwise(batch_fps: &[u8], n_mols: usize) -> Result<String, String> {
    if batch_fps.len() < n_mols * BYTES_PER_FP || n_mols < 2 {
        return Err("fingerprint batch is smaller than n_mols * 256 bytes".into());
    }
    let fps: Vec<[u64; WORDS]> = (0..n_mols)
        .map(|index| words(&batch_fps[index * BYTES_PER_FP..(index + 1) * BYTES_PER_FP]))
        .collect();
    let mut matrix = vec![vec![0.0f64; n_mols]; n_mols];
    let mut total = 0.0;
    let mut pairs = 0usize;
    for i in 0..n_mols {
        for j in (i + 1)..n_mols {
            let score = similarity(&fps[i], &fps[j]);
            matrix[i][j] = score;
            matrix[j][i] = score;
            total += score;
            pairs += 1;
        }
    }
    let mean = if pairs == 0 { 0.0 } else { total / pairs as f64 };
    let rows: Vec<Vec<f64>> = matrix
        .iter()
        .map(|row| row.iter().map(|value| (value * 1e6).round_ties_even() / 1e6).collect())
        .collect();
    Ok(json!({
        "ok": true,
        "n_mols": n_mols,
        "matrix": rows,
        "mean_similarity": (mean * 1e6).round_ties_even() / 1e6,
        "mean_diversity": ((1.0 - mean) * 1e6).round_ties_even() / 1e6,
    })
    .to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Value;

    fn fp(bits: &[usize]) -> Vec<u8> {
        let mut out = vec![0u8; BYTES_PER_FP];
        for bit in bits {
            out[bit / 8] |= 1 << (bit % 8);
        }
        out
    }

    #[test]
    fn exact_match_scores_one() {
        let query = fp(&[0, 5, 99, 2047]);
        let mut db = query.clone();
        db.extend(fp(&[1, 2, 3]));
        let value: Value = serde_json::from_str(&top_k(&query, &db, 2).unwrap()).unwrap();
        assert_eq!(value["matches"][0][1], 1.0);
        assert_eq!(value["matches"][0][0], 0);
    }

    #[test]
    fn pairwise_matrix_is_symmetric() {
        let mut batch = fp(&[1, 2, 3]);
        batch.extend(fp(&[1, 2, 4]));
        let value: Value = serde_json::from_str(&pairwise(&batch, 2).unwrap()).unwrap();
        assert_eq!(value["matrix"][0][1], value["matrix"][1][0]);
    }
}
