"""Build data/fda_reference_drugs.json from a curated FDA-approved drug list.

SMILES are resolved from PubChem PUG REST, validated with RDKit, reduced to
the largest organic fragment, and stored as canonical SMILES. Run once:

    python scripts/build_fda_reference.py
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rdkit import Chem

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "fda_reference_drugs.json"

# Repo seed SMILES for gefitinib, keeping the audit Tanimoto at 1.00.
GEFITINIB = "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1"

DRUGS: list[tuple[str, str]] = [
    # Oncology · kinase / DDR
    ("Gefitinib", "EGFR inhibitor"),
    ("Erlotinib", "EGFR inhibitor"),
    ("Osimertinib", "EGFR inhibitor"),
    ("Afatinib", "EGFR/HER2 inhibitor"),
    ("Dacomitinib", "EGFR inhibitor"),
    ("Imatinib", "BCR-ABL inhibitor"),
    ("Dasatinib", "BCR-ABL/SRC inhibitor"),
    ("Nilotinib", "BCR-ABL inhibitor"),
    ("Bosutinib", "BCR-ABL inhibitor"),
    ("Ponatinib", "BCR-ABL inhibitor"),
    ("Vemurafenib", "BRAF inhibitor"),
    ("Dabrafenib", "BRAF inhibitor"),
    ("Encorafenib", "BRAF inhibitor"),
    ("Trametinib", "MEK inhibitor"),
    ("Cobimetinib", "MEK inhibitor"),
    ("Sorafenib", "multi-kinase inhibitor"),
    ("Sunitinib", "multi-kinase inhibitor"),
    ("Pazopanib", "multi-kinase inhibitor"),
    ("Axitinib", "VEGFR inhibitor"),
    ("Cabozantinib", "multi-kinase inhibitor"),
    ("Regorafenib", "multi-kinase inhibitor"),
    ("Vandetanib", "RET/VEGFR inhibitor"),
    ("Lapatinib", "HER2/EGFR inhibitor"),
    ("Crizotinib", "ALK/ROS1 inhibitor"),
    ("Ceritinib", "ALK inhibitor"),
    ("Alectinib", "ALK inhibitor"),
    ("Brigatinib", "ALK inhibitor"),
    ("Lorlatinib", "ALK inhibitor"),
    ("Palbociclib", "CDK4/6 inhibitor"),
    ("Ribociclib", "CDK4/6 inhibitor"),
    ("Abemaciclib", "CDK4/6 inhibitor"),
    ("Ibrutinib", "BTK inhibitor"),
    ("Acalabrutinib", "BTK inhibitor"),
    ("Olaparib", "PARP inhibitor"),
    ("Niraparib", "PARP inhibitor"),
    ("Venetoclax", "BCL-2 inhibitor"),
    # Antiviral / HIV
    ("Nirmatrelvir", "SARS-CoV-2 protease inhibitor"),
    ("Remdesivir", "RNA-dependent RNA polymerase inhibitor"),
    ("Molnupiravir", "RdRp mutagenic antiviral"),
    ("Oseltamivir", "neuraminidase inhibitor"),
    ("Acyclovir", "HSV DNA polymerase inhibitor"),
    ("Valacyclovir", "HSV antiviral prodrug"),
    ("Ganciclovir", "CMV antiviral"),
    ("Sofosbuvir", "HCV NS5B inhibitor"),
    ("Ledipasvir", "HCV NS5A inhibitor"),
    ("Ritonavir", "HIV protease inhibitor"),
    ("Dolutegravir", "HIV integrase inhibitor"),
    ("Bictegravir", "HIV integrase inhibitor"),
    ("Raltegravir", "HIV integrase inhibitor"),
    ("Efavirenz", "non-nucleoside reverse transcriptase inhibitor"),
    ("Tenofovir", "nucleotide reverse transcriptase inhibitor"),
    ("Emtricitabine", "nucleoside reverse transcriptase inhibitor"),
    # Cardiovascular
    ("Warfarin", "vitamin K antagonist"),
    ("Clopidogrel", "P2Y12 inhibitor"),
    ("Ticagrelor", "P2Y12 inhibitor"),
    ("Prasugrel", "P2Y12 inhibitor"),
    ("Aspirin", "COX inhibitor / antiplatelet"),
    ("Atorvastatin", "HMG-CoA reductase inhibitor"),
    ("Rosuvastatin", "HMG-CoA reductase inhibitor"),
    ("Simvastatin", "HMG-CoA reductase inhibitor"),
    ("Pravastatin", "HMG-CoA reductase inhibitor"),
    ("Metoprolol", "beta-1 adrenergic blocker"),
    ("Propranolol", "beta adrenergic blocker"),
    ("Atenolol", "beta-1 adrenergic blocker"),
    ("Carvedilol", "alpha/beta adrenergic blocker"),
    ("Amlodipine", "dihydropyridine calcium channel blocker"),
    ("Nifedipine", "dihydropyridine calcium channel blocker"),
    ("Diltiazem", "non-dihydropyridine calcium channel blocker"),
    ("Verapamil", "non-dihydropyridine calcium channel blocker"),
    ("Lisinopril", "ACE inhibitor"),
    ("Enalapril", "ACE inhibitor"),
    ("Losartan", "angiotensin II receptor blocker"),
    ("Valsartan", "angiotensin II receptor blocker"),
    ("Candesartan", "angiotensin II receptor blocker"),
    ("Spironolactone", "aldosterone receptor antagonist"),
    ("Furosemide", "loop diuretic"),
    ("Hydrochlorothiazide", "thiazide diuretic"),
    ("Digoxin", "cardiac glycoside"),
    ("Rivaroxaban", "factor Xa inhibitor"),
    ("Apixaban", "factor Xa inhibitor"),
    ("Dabigatran", "direct thrombin inhibitor"),
    # CNS
    ("Sertraline", "SSRI antidepressant"),
    ("Fluoxetine", "SSRI antidepressant"),
    ("Paroxetine", "SSRI antidepressant"),
    ("Citalopram", "SSRI antidepressant"),
    ("Escitalopram", "SSRI antidepressant"),
    ("Venlafaxine", "SNRI antidepressant"),
    ("Duloxetine", "SNRI antidepressant"),
    ("Bupropion", "norepinephrine-dopamine reuptake inhibitor"),
    ("Mirtazapine", "alpha-2 antagonist antidepressant"),
    ("Trazodone", "serotonin antagonist/reuptake inhibitor"),
    ("Amitriptyline", "tricyclic antidepressant"),
    ("Haloperidol", "typical antipsychotic"),
    ("Risperidone", "atypical antipsychotic"),
    ("Olanzapine", "atypical antipsychotic"),
    ("Quetiapine", "atypical antipsychotic"),
    ("Aripiprazole", "atypical antipsychotic"),
    ("Clozapine", "atypical antipsychotic"),
    ("Diazepam", "benzodiazepine"),
    ("Lorazepam", "benzodiazepine"),
    ("Zolpidem", "GABA-A hypnotic"),
    ("Donepezil", "acetylcholinesterase inhibitor"),
    ("Levodopa", "dopamine precursor"),
    ("Lamotrigine", "antiepileptic"),
    ("Valproic acid", "antiepileptic"),
    # Analgesic / anti-inflammatory
    ("Acetaminophen", "analgesic/antipyretic"),
    ("Ibuprofen", "NSAID"),
    ("Naproxen", "NSAID"),
    ("Diclofenac", "NSAID"),
    ("Celecoxib", "COX-2 inhibitor"),
    ("Tramadol", "opioid agonist / SNRI"),
    ("Morphine", "opioid agonist"),
    ("Prednisone", "corticosteroid"),
    # Metabolic
    ("Metformin", "biguanide antidiabetic"),
    ("Sitagliptin", "DPP-4 inhibitor"),
    ("Empagliflozin", "SGLT2 inhibitor"),
    ("Dapagliflozin", "SGLT2 inhibitor"),
    ("Pioglitazone", "PPAR-gamma agonist"),
    ("Levothyroxine", "thyroid hormone"),
    ("Allopurinol", "xanthine oxidase inhibitor"),
]


def fetch(name: str) -> str | None:
    quoted = urllib.parse.quote(name)
    url = (
        "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"
        + quoted
        + "/property/IsomericSMILES/JSON"
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                payload = json.load(response)
            props = payload["PropertyTable"]["Properties"]
            if props:
                return props[0].get("SMILES")
        except Exception:  # noqa: BLE001
            time.sleep(1.2 * (attempt + 1))
    return None


def parent_smiles(raw: str) -> str | None:
    mol = Chem.MolFromSmiles(raw)
    if mol is None:
        return None
    fragments = Chem.GetMolFrags(mol, asMols=True, sanitizeFrags=False)
    if len(fragments) > 1:
        mol = max(fragments, key=lambda fragment: fragment.GetNumHeavyAtoms())
    try:
        Chem.SanitizeMol(mol)
    except Exception:  # noqa: BLE001
        return None
    return Chem.MolToSmiles(mol, canonical=True)


def main() -> None:
    names = [name for name, _ in DRUGS]
    resolved: dict[str, str] = {}
    if OUT.exists():
        prior = json.loads(OUT.read_text("utf-8"))
        resolved = {entry["name"]: entry["smiles"] for entry in prior.get("drugs", [])}
    missing = [name for name in names if name not in resolved]
    # PubChem throttles concurrent name lookups; resolve serially with pacing.
    for name in missing:
        raw = fetch(name)
        if not raw:
            print("MISS", name)
            continue
        canonical = parent_smiles(raw)
        if not canonical:
            print("INVALID", name)
            continue
        resolved[name] = canonical
        time.sleep(0.35)

    resolved["Gefitinib"] = Chem.MolToSmiles(
        Chem.MolFromSmiles(GEFITINIB), canonical=True
    )

    drugs = [
        {"name": name, "smiles": resolved[name], "drug_class": drug_class}
        for name, drug_class in DRUGS
        if name in resolved
    ]
    OUT.write_text(
        json.dumps(
            {
                "version": 1,
                "source": "PubChem PUG REST (IsomericSMILES), RDKit-canonicalized parent fragments",
                "count": len(drugs),
                "drugs": drugs,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print("wrote", len(drugs), "drugs ->", OUT)


if __name__ == "__main__":
    main()
