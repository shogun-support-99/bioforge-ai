use serde_json::json;

const RESIDUE_MASS: [(&str, f64); 20] = [
    ("A", 89.0932), ("C", 121.1582), ("D", 133.1027), ("E", 147.1293),
    ("F", 165.1891), ("G", 75.0666), ("H", 155.1546), ("I", 131.1729),
    ("K", 146.1876), ("L", 131.1729), ("M", 149.2113), ("N", 132.1179),
    ("P", 115.1305), ("Q", 146.1445), ("R", 174.2010), ("S", 105.0926),
    ("T", 119.1192), ("V", 117.1463), ("W", 204.2252), ("Y", 181.1885),
];
const WATER: f64 = 18.0153;

const GRAVY: [(&str, f64); 20] = [
    ("A", 1.8), ("R", -4.5), ("N", -3.5), ("D", -3.5), ("C", 2.5),
    ("Q", -3.5), ("E", -3.5), ("G", -0.4), ("H", -3.2), ("I", 4.5),
    ("L", 3.8), ("K", -3.9), ("M", 1.9), ("F", 2.8), ("P", -1.6),
    ("S", -0.8), ("T", -0.7), ("W", -0.9), ("Y", -1.3), ("V", 4.2),
];

fn lookup(table: &[(&str, f64); 20], aa: char) -> Option<f64> {
    table.iter().find(|(key, _)| key.chars().next() == Some(aa)).map(|(_, v)| *v)
}

fn is_standard(aa: char) -> bool {
    "ACDEFGHIKLMNPQRSTVWY".contains(aa)
}

fn clean(sequence: &str) -> String {
    sequence
        .to_ascii_uppercase()
        .chars()
        .filter(|c| is_standard(*c))
        .collect()
}

fn charge_at_ph(seq: &str, ph: f64) -> f64 {
    let count = |aa: char| seq.chars().filter(|c| *c == aa).count() as f64;
    let nterm = if seq.is_empty() { ' ' } else { seq.chars().next().unwrap() };
    let cterm = seq.chars().last().unwrap_or(' ');
    let n_pk = match nterm {
        'A' => 7.59, 'M' => 7.0, 'S' => 6.93, 'P' => 8.36,
        'T' => 6.82, 'V' => 7.44, 'E' => 7.7, _ => 7.5,
    };
    let c_pk = match cterm { 'D' => 4.55, 'E' => 4.75, _ => 3.55 };
    let positive = count('K') / (10f64.powf(ph - 10.0) + 1.0)
        + count('R') / (10f64.powf(ph - 12.0) + 1.0)
        + count('H') / (10f64.powf(ph - 5.98) + 1.0)
        + 1.0 / (10f64.powf(ph - n_pk) + 1.0);
    let negative = 1.0 / (10f64.powf(c_pk - ph) + 1.0)
        + count('D') / (10f64.powf(4.05 - ph) + 1.0)
        + count('E') / (10f64.powf(4.45 - ph) + 1.0)
        + count('C') / (10f64.powf(9.0 - ph) + 1.0)
        + count('Y') / (10f64.powf(10.0 - ph) + 1.0);
    positive - negative
}

fn isoelectric(seq: &str) -> f64 {
    let mut low = 4.05f64;
    let mut high = 12.0f64;
    let mut ph = 7.775f64;
    for _ in 0..40 {
        let charge = charge_at_ph(seq, ph);
        if high - low <= 1e-7 {
            break;
        }
        if charge > 0.0 { low = ph; } else { high = ph; }
        ph = (low + high) / 2.0;
    }
    ph
}

pub fn profile(sequence: &str) -> Result<String, String> {
    let seq = clean(sequence);
    if seq.len() < 8 {
        return Ok(json!({
            "ok": false,
            "error": "sequence must contain at least 8 standard amino acids",
            "sequence_length": seq.len(),
        })
        .to_string());
    }
    let mut mw = 0.0;
    let mut gravy = 0.0;
    let mut aromatic = 0usize;
    for aa in seq.chars() {
        mw += lookup(&RESIDUE_MASS, aa).unwrap_or(0.0);
        gravy += lookup(&GRAVY, aa).unwrap_or(0.0);
        if aa == 'F' || aa == 'W' || aa == 'Y' {
            aromatic += 1;
        }
    }
    let length = seq.len() as f64;
    let mw = mw - (length - 1.0) * WATER;
    let pI = isoelectric(&seq);
    let charge74 = charge_at_ph(&seq, 7.4);

    let bytes = seq.as_bytes();
    let hydrophobic = |c: u8| matches!(c, b'I' | b'V' | b'L' | b'F' | b'M' | b'W');
    let mut windows = Vec::new();
    let mut start = 0usize;
    while start < bytes.len() {
        if hydrophobic(bytes[start]) {
            let mut end = start;
            while end < bytes.len() && hydrophobic(bytes[end]) {
                end += 1;
            }
            if end - start >= 5 {
                windows.push(json!({
                    "start": start + 1,
                    "end": end,
                    "length": end - start,
                    "sequence": &seq[start..end],
                }));
            }
            start = end;
        } else {
            start += 1;
        }
    }
    let cys_count = seq.chars().filter(|c| *c == 'C').count();
    let unpaired = cys_count % 2 == 1;
    let mut flags = Vec::new();
    if !windows.is_empty() {
        flags.push(format!("{} hydrophobic aggregation window(s) >= 5", windows.len()));
    }
    if unpaired {
        flags.push("unpaired cysteine".to_string());
    }

    Ok(json!({
        "ok": true,
        "sequence_length": seq.len(),
        "mw_kda": (mw / 1000.0 * 1000.0).round_ties_even() / 1000.0,
        "gravy": (gravy / length * 1000.0).round_ties_even() / 1000.0,
        "aromaticity": (aromatic as f64 / length * 1000.0).round_ties_even() / 1000.0,
        "isoelectric_point": (pI * 100.0).round_ties_even() / 100.0,
        "isoelectric_point_raw": pI,
        "net_charge_74": charge74,
        "aggregation_windows": windows,
        "cys_count": cys_count,
        "unpaired_cys": unpaired,
        "flags": flags,
        "source": "bioforge_accel · protparam.rs",
    })
    .to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Value;

    #[test]
    fn profiler_matches_known_sequence_shape() {
        let value: Value = serde_json::from_str(&profile("MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQ").unwrap()).unwrap();
        assert_eq!(value["ok"], true);
        let pi = value["isoelectric_point_raw"].as_f64().unwrap();
        assert!(pi > 8.0 && pi < 11.0);
        assert!(value["mw_kda"].as_f64().unwrap() > 3.0);
    }

    #[test]
    fn short_sequence_is_rejected() {
        let value: Value = serde_json::from_str(&profile("MK").unwrap()).unwrap();
        assert_eq!(value["ok"], false);
    }
}
