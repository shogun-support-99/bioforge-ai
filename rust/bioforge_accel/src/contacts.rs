use serde_json::{json, Value};
use std::collections::HashMap;

const HBOND_MAX: f64 = 3.5;
const HYDROPHOBIC_MAX: f64 = 4.0;
const CLASH_MAX: f64 = 2.5;
const COVALENT_MAX: f64 = 2.05;
const CELL: f64 = 4.0;

#[derive(Clone, Debug)]
struct Atom {
    name: String,
    element: String,
    resname: String,
    resi: i32,
    chain: String,
    coord: [f64; 3],
}

fn element_from_name(name: &str) -> String {
    let cleaned = name.trim().trim_start_matches(|c: char| c.is_ascii_digit());
    cleaned
        .chars()
        .next()
        .unwrap_or('C')
        .to_ascii_uppercase()
        .to_string()
}

fn parse_pdb(text: &str) -> Vec<Atom> {
    let mut atoms = Vec::new();
    for line in text.lines() {
        if !line.starts_with("ATOM  ") {
            continue;
        }
        if line.len() < 54 {
            continue;
        }
        let get = |a: usize, b: usize| -> String {
            line.get(a..b).unwrap_or("").trim().to_string()
        };
        let name = get(12, 16);
        let mut element = get(76, 78);
        if element.is_empty() {
            element = element_from_name(&name);
        }
        if element.eq_ignore_ascii_case("H") || element.is_empty() {
            continue;
        }
        let resname = get(17, 20);
        let chain = get(21, 22);
        let resi = get(22, 26).parse::<i32>().unwrap_or(0);
        let x = get(30, 38).parse::<f64>().unwrap_or(f64::NAN);
        let y = get(38, 46).parse::<f64>().unwrap_or(f64::NAN);
        let z = get(46, 54).parse::<f64>().unwrap_or(f64::NAN);
        if !x.is_finite() || !y.is_finite() || !z.is_finite() {
            continue;
        }
        atoms.push(Atom {
            name,
            element: element.to_ascii_uppercase(),
            resname,
            resi,
            chain,
            coord: [x, y, z],
        });
    }
    atoms
}

fn parse_cif(text: &str) -> Vec<Atom> {
    let mut columns: Vec<String> = Vec::new();
    let mut atoms = Vec::new();
    let mut in_loop = false;
    for line in text.lines() {
        let trimmed = line.trim();
        if trimmed.starts_with("_atom_site.") {
            columns.push(trimmed.to_string());
            in_loop = true;
            continue;
        }
        if !in_loop {
            continue;
        }
        if trimmed.starts_with("ATOM ") || trimmed.starts_with("HETATM ") {
            let values: Vec<&str> = trimmed.split_whitespace().collect();
            if values.len() < columns.len() {
                continue;
            }
            let idx = |suffix: &str| -> Option<usize> {
                columns
                    .iter()
                    .position(|col| col == &format!("_atom_site.{}", suffix))
            };
            let group = idx("group_PDB").and_then(|i| values.get(i)).copied().unwrap_or("");
            if group != "ATOM" {
                continue;
            }
            let element = idx("type_symbol")
                .and_then(|i| values.get(i))
                .copied()
                .unwrap_or("C")
                .to_ascii_uppercase();
            if element == "H" {
                continue;
            }
            let name = idx("label_atom_id")
                .and_then(|i| values.get(i))
                .copied()
                .unwrap_or("")
                .to_string();
            let resname = idx("label_comp_id")
                .and_then(|i| values.get(i))
                .copied()
                .unwrap_or("")
                .to_string();
            let chain = idx("label_asym_id")
                .and_then(|i| values.get(i))
                .copied()
                .unwrap_or("")
                .to_string();
            let resi = idx("auth_seq_id")
                .and_then(|i| values.get(i))
                .copied()
                .unwrap_or("0")
                .parse::<i32>()
                .or_else(|_| {
                    idx("label_seq_id")
                        .and_then(|i| values.get(i))
                        .copied()
                        .unwrap_or("0")
                        .parse::<i32>()
                })
                .unwrap_or(0);
            let getf = |suffix: &str| -> Option<f64> {
                idx(suffix)
                    .and_then(|i| values.get(i))
                    .and_then(|v| v.parse::<f64>().ok())
            };
            let (x, y, z) = match (getf("Cartn_x"), getf("Cartn_y"), getf("Cartn_z")) {
                (Some(x), Some(y), Some(z)) => (x, y, z),
                _ => continue,
            };
            atoms.push(Atom {
                name,
                element,
                resname,
                resi,
                chain,
                coord: [x, y, z],
            });
        } else if !trimmed.is_empty() && !trimmed.starts_with('#') && !trimmed.starts_with("loop_") {
            if !columns.is_empty() {
                break;
            }
        }
    }
    atoms
}

fn parse_sdf_ligand(text: &str) -> Result<Vec<Atom>, String> {
    let first_pose = text.split("$$$$").next().unwrap_or(text);
    let lines: Vec<&str> = first_pose.lines().collect();
    if lines.len() < 4 {
        return Err("ligand SDF is too short".into());
    }
    let counts = lines[3];
    let atom_count = counts
        .get(0..3)
        .unwrap_or("")
        .trim()
        .parse::<usize>()
        .map_err(|_| "ligand SDF counts line is invalid".to_string())?;
    let mut atoms = Vec::new();
    let mut heavy_index = 0usize;
    for line in lines.iter().skip(4).take(atom_count) {
        if line.len() < 34 {
            continue;
        }
        let x = line.get(0..10).unwrap_or("").trim().parse::<f64>().unwrap_or(f64::NAN);
        let y = line.get(10..20).unwrap_or("").trim().parse::<f64>().unwrap_or(f64::NAN);
        let z = line.get(20..30).unwrap_or("").trim().parse::<f64>().unwrap_or(f64::NAN);
        let symbol = line.get(31..34).unwrap_or("").trim();
        let element = if symbol.is_empty() {
            element_from_name(line.get(0..3).unwrap_or(""))
        } else {
            symbol.to_ascii_uppercase()
        };
        if element == "H" {
            continue;
        }
        if !x.is_finite() || !y.is_finite() || !z.is_finite() {
            continue;
        }
        heavy_index += 1;
        atoms.push(Atom {
            name: format!("{}{}", element, heavy_index),
            element,
            resname: String::new(),
            resi: 0,
            chain: String::new(),
            coord: [x, y, z],
        });
    }
    if atoms.is_empty() {
        return Err("ligand SDF has no heavy atoms".into());
    }
    Ok(atoms)
}

fn dist(a: &[f64; 3], b: &[f64; 3]) -> f64 {
    ((a[0] - b[0]).powi(2) + (a[1] - b[1]).powi(2) + (a[2] - b[2]).powi(2)).sqrt()
}

fn classify(protein: &str, ligand: &str, d: f64) -> Option<&'static str> {
    let pair = (protein == "C" && ligand == "S") || (protein == "S" && ligand == "C");
    if d <= COVALENT_MAX && pair {
        return Some("covalent");
    }
    if d < CLASH_MAX {
        return Some("clash");
    }
    if d <= HBOND_MAX
        && (protein == "N" || protein == "O")
        && (ligand == "N" || ligand == "O")
    {
        return Some("hbond");
    }
    if d <= HYDROPHOBIC_MAX && protein == "C" && ligand == "C" {
        return Some("hydrophobic");
    }
    None
}

fn order(kind: &str) -> u8 {
    match kind {
        "hbond" => 0,
        "hydrophobic" => 1,
        "covalent" => 2,
        "clash" => 3,
        _ => 9,
    }
}

fn grid_key(coord: &[f64; 3]) -> (i32, i32, i32) {
    (
        (coord[0] / CELL).floor() as i32,
        (coord[1] / CELL).floor() as i32,
        (coord[2] / CELL).floor() as i32,
    )
}

fn build_grid(atoms: &[Atom]) -> HashMap<(i32, i32, i32), Vec<usize>> {
    let mut grid: HashMap<(i32, i32, i32), Vec<usize>> = HashMap::new();
    for (index, atom) in atoms.iter().enumerate() {
        grid.entry(grid_key(&atom.coord)).or_default().push(index);
    }
    grid
}

fn backbone_clash_fraction(atoms: &[Atom]) -> (usize, f64) {
    let grid = build_grid(atoms);
    let mut pairs = 0usize;
    for (i, atom) in atoms.iter().enumerate() {
        let (cx, cy, cz) = grid_key(&atom.coord);
        for dx in -1..=1 {
            for dy in -1..=1 {
                for dz in -1..=1 {
                    if let Some(bucket) = grid.get(&(cx + dx, cy + dy, cz + dz)) {
                        for &j in bucket {
                            if j <= i {
                                continue;
                            }
                            let other = &atoms[j];
                            if (atom.resi - other.resi).abs() <= 1 {
                                continue;
                            }
                            if dist(&atom.coord, &other.coord) < CLASH_MAX {
                                pairs += 1;
                            }
                        }
                    }
                }
            }
        }
    }
    let fraction = if atoms.is_empty() {
        0.0
    } else {
        (pairs as f64 / atoms.len() as f64 * 1e6).round_ties_even() / 1e6
    };
    (pairs, fraction)
}


fn charged_protein_atom(name: &str, element: &str) -> bool {
    let basic = element == "N" && matches!(name, "NZ" | "NH1" | "NH2" | "NE" | "ND1" | "NE2");
    let acidic = element == "O" && matches!(name, "OD1" | "OD2" | "OE1" | "OE2");
    basic || acidic
}

fn salt_bridge_rows(protein: &[Atom], ligand_atoms: &[Atom]) -> Vec<Value> {
    let grid = build_grid(protein);
    let mut best: HashMap<(String, i32, String), (f64, Value)> = HashMap::new();
    for lig in ligand_atoms {
        if lig.element != "N" && lig.element != "O" {
            continue;
        }
        let (cx, cy, cz) = grid_key(&lig.coord);
        for dx in -1..=1 {
            for dy in -1..=1 {
                for dz in -1..=1 {
                    let Some(bucket) = grid.get(&(cx + dx, cy + dy, cz + dz)) else {
                        continue;
                    };
                    for &pindex in bucket {
                        let prot = &protein[pindex];
                        if !charged_protein_atom(&prot.name, &prot.element) {
                            continue;
                        }
                        let d = dist(&lig.coord, &prot.coord);
                        if d > 4.0 {
                            continue;
                        }
                        let key = (prot.chain.clone(), prot.resi, lig.name.clone());
                        let row = json!({
                            "identity": format!("{}:{}:{}:{}", prot.chain, prot.resi, prot.name, lig.name),
                            "chain": prot.chain,
                            "resi": prot.resi,
                            "resname": prot.resname,
                            "protein_atom": prot.name,
                            "ligand_atom": lig.name,
                            "distance": (d * 100.0).round_ties_even() / 100.0,
                        });
                        match best.get(&key) {
                            Some((current, _)) if *current <= d => {}
                            _ => {
                                best.insert(key, (d, row));
                            }
                        }
                    }
                }
            }
        }
    }
    let mut rows: Vec<Value> = best.into_values().map(|(_, row)| row).collect();
    rows.sort_by(|a, b| {
        let da = a["distance"].as_f64().unwrap_or(f64::MAX);
        let db = b["distance"].as_f64().unwrap_or(f64::MAX);
        da.partial_cmp(&db).unwrap_or(std::cmp::Ordering::Equal)
    });
    rows
}

pub fn compute(structure_text: &str, fmt: &str, ligand: &str) -> Result<String, String> {
    if structure_text.trim().is_empty() {
        return Err("protein structure is empty".into());
    }
    let protein = if fmt.eq_ignore_ascii_case("cif") || fmt.eq_ignore_ascii_case("mmcif") {
        parse_cif(structure_text)
    } else {
        parse_pdb(structure_text)
    };
    if protein.is_empty() {
        return Err("protein structure has no heavy atoms".into());
    }
    let (clash_pairs, clash_fraction) = backbone_clash_fraction(&protein);

    if ligand.trim().is_empty() {
        return Ok(json!({
            "ok": true,
            "contacts": [],
            "summary": {
                "total": 0, "hbond": 0, "hydrophobic": 0, "covalent": 0, "clash": 0,
                "residues": 0, "min_distance": Value::Null, "top_contact": Value::Null,
            },
            "thresholds": {"hbond": HBOND_MAX, "hydrophobic": HYDROPHOBIC_MAX, "clash": CLASH_MAX, "covalent": COVALENT_MAX},
            "protein_atom_count": protein.len(),
            "ligand_atom_count": 0,
            "backbone_clash_pairs": clash_pairs,
            "backbone_clash_fraction": clash_fraction,
            "salt_bridges": [],
        })
        .to_string());
    }

    let ligand_atoms = parse_sdf_ligand(ligand)?;
    let salt_bridges = salt_bridge_rows(&protein, &ligand_atoms);
    let grid = build_grid(&protein);
    let mut rows: Vec<Value> = Vec::new();
    let mut best: HashMap<(i32, String), (usize, f64)> = HashMap::new();

    for lig in &ligand_atoms {
        let (cx, cy, cz) = grid_key(&lig.coord);
        for dx in -1..=1 {
            for dy in -1..=1 {
                for dz in -1..=1 {
                    let Some(bucket) = grid.get(&(cx + dx, cy + dy, cz + dz)) else {
                        continue;
                    };
                    for &pindex in bucket {
                        let prot = &protein[pindex];
                        let d = dist(&lig.coord, &prot.coord);
                        if d > HYDROPHOBIC_MAX.max(HBOND_MAX) {
                            continue;
                        }
                        let Some(kind) = classify(&prot.element, &lig.element, d) else {
                            continue;
                        };
                        let key = (prot.resi, kind.to_string());
                        let row = json!({
                            "id": format!("{}:{}:{}:{}:{}", prot.chain, prot.resi, kind, prot.name, lig.name),
                            "type": kind,
                            "label": format!("{}{}", prot.resname, prot.resi),
                            "chain": prot.chain,
                            "resi": prot.resi,
                            "resname": prot.resname,
                            "protein_atom": prot.name,
                            "ligand_atom": lig.name,
                            "distance": (d * 100.0).round_ties_even() / 100.0,
                            "protein_xyz": [
                                (prot.coord[0] * 1000.0).round_ties_even() / 1000.0,
                                (prot.coord[1] * 1000.0).round_ties_even() / 1000.0,
                                (prot.coord[2] * 1000.0).round_ties_even() / 1000.0,
                            ],
                            "ligand_xyz": [
                                (lig.coord[0] * 1000.0).round_ties_even() / 1000.0,
                                (lig.coord[1] * 1000.0).round_ties_even() / 1000.0,
                                (lig.coord[2] * 1000.0).round_ties_even() / 1000.0,
                            ],
                        });
                        match best.get(&key) {
                            Some(&(index, current)) => {
                                if d < current {
                                    rows[index] = row;
                                    best.insert(key, (index, d));
                                }
                            }
                            None => {
                                best.insert(key, (rows.len(), d));
                                rows.push(row);
                            }
                        }
                    }
                }
            }
        }
    }

    rows.sort_by(|a, b| {
        let ka = order(a["type"].as_str().unwrap_or(""));
        let kb = order(b["type"].as_str().unwrap_or(""));
        ka.cmp(&kb).then_with(|| {
            let da = a["distance"].as_f64().unwrap_or(f64::MAX);
            let db = b["distance"].as_f64().unwrap_or(f64::MAX);
            da.partial_cmp(&db).unwrap_or(std::cmp::Ordering::Equal)
        })
    });

    let mut per_type: HashMap<String, usize> = HashMap::new();
    rows.retain(|row| {
        let kind = row["type"].as_str().unwrap_or("").to_string();
        let count = per_type.entry(kind).or_insert(0);
        if *count >= 24 {
            return false;
        }
        *count += 1;
        true
    });

    let mut counts = HashMap::new();
    for row in &rows {
        *counts.entry(row["type"].as_str().unwrap_or("").to_string()).or_insert(0) += 1;
    }
    let total = rows.len();
    let residues: std::collections::HashSet<(String, i64)> = rows
        .iter()
        .map(|row| {
            (
                row["chain"].as_str().unwrap_or("").to_string(),
                row["resi"].as_i64().unwrap_or(0),
            )
        })
        .collect();
    let min_distance = rows
        .iter()
        .filter_map(|row| row["distance"].as_f64())
        .fold(None::<f64>, |acc, value| Some(acc.map_or(value, |m| m.min(value))));
    let top_contact = rows
        .first()
        .and_then(|row| row["label"].as_str())
        .map(|value| Value::String(value.to_string()))
        .unwrap_or(Value::Null);

    Ok(json!({
        "ok": !rows.is_empty(),
        "contacts": rows,
        "summary": {
            "total": total,
            "salt_bridges": salt_bridges.len(),
            "hbond": counts.get("hbond").copied().unwrap_or(0),
            "hydrophobic": counts.get("hydrophobic").copied().unwrap_or(0),
            "covalent": counts.get("covalent").copied().unwrap_or(0),
            "clash": counts.get("clash").copied().unwrap_or(0),
            "residues": residues.len(),
            "min_distance": min_distance,
            "top_contact": top_contact,
        },
        "thresholds": {"hbond": HBOND_MAX, "hydrophobic": HYDROPHOBIC_MAX, "clash": CLASH_MAX, "covalent": COVALENT_MAX},
        "protein_atom_count": protein.len(),
        "ligand_atom_count": ligand_atoms.len(),
        "backbone_clash_pairs": clash_pairs,
        "backbone_clash_fraction": clash_fraction,
        "salt_bridges": salt_bridges,
    })
    .to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pdb_ligand_hbond_is_classified() {
        let pdb = "ATOM      1  N   ALA A   1      0.000   0.000   0.000  1.00 10.00           N\nATOM      2  CA  ALA A   1      1.000   0.000   0.000  1.00 10.00           C\nEND\n";
        let sdf = "lig\n  test\n\n  1  0  0  0  0  0  0  0  0  0999 V2000\n    0.0000    2.9000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0\nM  END\n";
        let value: Value = serde_json::from_str(&compute(pdb, "pdb", sdf).unwrap()).unwrap();
        assert_eq!(value["summary"]["hbond"], 1);
        assert_eq!(value["contacts"][0]["type"], "hbond");
    }

    #[test]
    fn cif_parser_reads_atom_site() {
        let cif = "data_test\nloop_\n_atom_site.group_PDB\n_atom_site.type_symbol\n_atom_site.label_atom_id\n_atom_site.label_comp_id\n_atom_site.label_asym_id\n_atom_site.auth_seq_id\n_atom_site.Cartn_x\n_atom_site.Cartn_y\n_atom_site.Cartn_z\nATOM C CA ALA A 1 0.0 0.0 0.0\n";
        let value: Value = serde_json::from_str(&compute(cif, "mmcif", "").unwrap()).unwrap();
        assert_eq!(value["protein_atom_count"], 1);
    }
}
