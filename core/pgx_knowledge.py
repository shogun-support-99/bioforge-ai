"""Curated CYP450 drug-interaction and CPIC pharmacogenomics knowledge.

This is a deliberately small, auditable knowledge base for the BioForge AI
Drug Safety studio. It is not a substitute for a live DDI database, a
pharmacist, or clinical judgement.

Sources: FDA drug labels, CPIC guidelines and ClinPGx gene-drug pair levels.
Each drug records its CYP450 roles (substrate / inhibitor / inducer), a short
mechanistic note, and zero or more CPIC-aligned gene alerts.
"""

from __future__ import annotations

import copy
import re
from typing import Any

ENZYMES = ("CYP1A2", "CYP2C9", "CYP2C19", "CYP2D6", "CYP3A4", "CYP3A5")

COMMON_CO_MEDS = (
    "Omeprazole",
    "Simvastatin",
    "Metoprolol",
    "Fluconazole",
    "Paroxetine",
    "Amiodarone",
    "Rifampin",
    "Voriconazole",
    "Clarithromycin",
    "Diltiazem",
)

DRUGS: dict[str, dict[str, Any]] = {
    "clopidogrel": {
        "name": "Clopidogrel",
        "drug_class": "P2Y12 antiplatelet prodrug",
        "mw": 321.82,
        "prodrug": True,
        "cyp": {
            "CYP2C19": {
                "substrate": "major",
                "critical": True,
                "effect": "bioactivation to the active thiol metabolite",
                "note": "CYP2C19 is the rate-limiting activation step.",
            },
            "CYP3A4": {"substrate": "minor", "effect": "minor oxidative metabolism"},
            "CYP2C9": {"substrate": "minor", "effect": "minor oxidative metabolism"},
        },
        "pgx": [
            {
                "gene": "CYP2C19",
                "phenotype": "Poor Metabolizer",
                "genotype": "*2/*2, *2/*3, *3/*3",
                "cpic_level": "A",
                "risk": "high",
                "title": "CYP2C19 *2/*3 Poor Metabolizer",
                "recommendation": "Avoid standard clopidogrel dosing; use prasugrel or ticagrelor if not contraindicated.",
                "actionability": "High",
                "variants": "*2, *3",
                "source": "CPIC CYP2C19-clopidogrel guideline",
            }
        ],
    },
    "warfarin": {
        "name": "Warfarin",
        "drug_class": "Vitamin K antagonist anticoagulant",
        "mw": 308.33,
        "cyp": {
            "CYP2C9": {
                "substrate": "major",
                "critical": True,
                "effect": "metabolism of the more potent S-enantiomer",
                "note": "Narrow therapeutic index; CYP2C9 inhibitors raise INR.",
            },
            "CYP3A4": {"substrate": "minor", "effect": "metabolism of the R-enantiomer"},
            "CYP1A2": {"substrate": "minor", "effect": "minor oxidative metabolism"},
        },
        "pgx": [
            {
                "gene": "CYP2C9",
                "phenotype": "Decreased Metabolizer",
                "genotype": "*2/*2, *2/*3, *3/*3",
                "cpic_level": "A",
                "risk": "high",
                "title": "CYP2C9 *2/*3 Decreased Metabolizer",
                "recommendation": "Reduce the initial warfarin dose and monitor INR closely; avoid loading doses.",
                "actionability": "High",
                "variants": "*2, *3",
                "source": "CPIC warfarin guideline",
            },
            {
                "gene": "VKORC1",
                "phenotype": "Sensitive Phenotype",
                "genotype": "c.-1639G>A (AA)",
                "cpic_level": "A",
                "risk": "moderate",
                "title": "VKORC1 c.-1639G>A Sensitive Phenotype",
                "recommendation": "Initiate with a reduced warfarin dose and track INR frequently.",
                "actionability": "High",
                "variants": "rs9923231 AA",
                "source": "CPIC warfarin guideline",
            },
        ],
    },
    "metoprolol": {
        "name": "Metoprolol",
        "drug_class": "Beta-1 selective adrenergic blocker",
        "mw": 267.36,
        "cyp": {
            "CYP2D6": {
                "substrate": "major",
                "critical": True,
                "effect": "hepatic metabolism to inactive metabolites",
                "note": "CYP2D6 poor metabolizers have markedly higher metoprolol exposure.",
            }
        },
        "pgx": [
            {
                "gene": "CYP2D6",
                "phenotype": "Poor Metabolizer",
                "genotype": "*4/*4, *3/*4, *5/*5",
                "cpic_level": "B",
                "risk": "moderate",
                "title": "CYP2D6 Poor Metabolizer",
                "recommendation": "Start at the lowest recommended metoprolol dose, titrate to effect, and monitor for bradycardia; consider another beta-blocker.",
                "actionability": "Moderate",
                "variants": "*3, *4, *5, *6",
                "source": "CPIC beta-blocker guideline",
            }
        ],
    },
    "simvastatin": {
        "name": "Simvastatin",
        "drug_class": "HMG-CoA reductase inhibitor",
        "mw": 418.57,
        "cyp": {
            "CYP3A4": {
                "substrate": "major",
                "critical": True,
                "effect": "first-pass oxidative metabolism",
                "note": "CYP3A4 inhibitors increase simvastatin exposure and myopathy risk.",
            },
            "CYP3A5": {"substrate": "minor", "effect": "minor oxidative metabolism"},
        },
        "pgx": [
            {
                "gene": "SLCO1B1",
                "phenotype": "Decreased Function",
                "genotype": "c.521T>C (CT or TT)",
                "cpic_level": "A",
                "risk": "high",
                "title": "SLCO1B1 c.521T>C Decreased Function",
                "recommendation": "Use a lower simvastatin dose or choose rosuvastatin/pravastatin; avoid the 80 mg dose.",
                "actionability": "High",
                "variants": "rs4149056 CT/TT",
                "source": "CPIC statin guideline",
            }
        ],
    },
    "omeprazole": {
        "name": "Omeprazole",
        "drug_class": "Proton pump inhibitor",
        "mw": 345.42,
        "cyp": {
            "CYP2C19": {
                "substrate": "major",
                "inhibitor": "strong",
                "effect": "CYP2C19-mediated metabolism with simultaneous CYP2C19 inhibition",
                "note": "Strong CYP2C19 inhibitor; can block clopidogrel activation.",
            },
            "CYP3A4": {"substrate": "minor", "effect": "minor oxidative metabolism"},
        },
        "pgx": [
            {
                "gene": "CYP2C19",
                "phenotype": "Poor Metabolizer",
                "genotype": "*2/*2, *2/*3, *3/*3",
                "cpic_level": "B",
                "risk": "moderate",
                "title": "CYP2C19 Poor Metabolizer",
                "recommendation": "Initiate standard dosing; for chronic therapy with response, consider a 50% dose reduction and monitor.",
                "actionability": "Moderate",
                "variants": "*2, *3",
                "source": "CPIC CYP2C19-PPI guideline",
            }
        ],
    },
    "esomeprazole": {
        "name": "Esomeprazole",
        "drug_class": "Proton pump inhibitor",
        "mw": 345.42,
        "cyp": {
            "CYP2C19": {
                "substrate": "major",
                "critical": True,
                "inhibitor": "strong",
                "effect": "CYP2C19-mediated metabolism with strong CYP2C19 inhibition",
                "note": "S-enantiomer of omeprazole; strong CYP2C19 inhibitor.",
            },
            "CYP3A4": {"substrate": "minor", "effect": "minor oxidative metabolism"},
        },
        "pgx": [
            {
                "gene": "CYP2C19",
                "phenotype": "Poor Metabolizer",
                "genotype": "*2/*2, *2/*3, *3/*3",
                "cpic_level": "B",
                "risk": "moderate",
                "title": "CYP2C19 Poor Metabolizer",
                "recommendation": "Initiate standard dosing; consider a 50% dose reduction for chronic therapy after response.",
                "actionability": "Moderate",
                "variants": "*2, *3",
                "source": "CPIC CYP2C19-PPI guideline",
            }
        ],
    },
    "gefitinib": {
        "name": "Gefitinib",
        "drug_class": "EGFR tyrosine kinase inhibitor",
        "mw": 446.90,
        "cyp": {
            "CYP3A4": {
                "substrate": "major",
                "critical": True,
                "effect": "primary oxidative metabolism",
                "note": "Strong CYP3A4 inhibitors increase gefitinib exposure.",
            },
            "CYP2D6": {
                "substrate": "minor",
                "inhibitor": "weak",
                "effect": "minor oxidative metabolism; weak CYP2D6 inhibition",
            },
        },
        "pgx": [],
    },
    "osimertinib": {
        "name": "Osimertinib",
        "drug_class": "Third-generation EGFR tyrosine kinase inhibitor",
        "mw": 499.61,
        "cyp": {
            "CYP3A4": {
                "substrate": "major",
                "critical": True,
                "effect": "primary oxidative metabolism",
                "note": "Strong CYP3A4 inducers reduce exposure; strong inhibitors increase exposure.",
            }
        },
        "pgx": [],
    },
    "fluconazole": {
        "name": "Fluconazole",
        "drug_class": "Azole antifungal",
        "mw": 306.27,
        "cyp": {
            "CYP2C9": {"inhibitor": "strong", "effect": "potent CYP2C9 inhibition"},
            "CYP2C19": {"inhibitor": "strong", "effect": "potent CYP2C19 inhibition"},
            "CYP3A4": {"inhibitor": "moderate", "effect": "moderate CYP3A4 inhibition"},
        },
        "pgx": [],
    },
    "ketoconazole": {
        "name": "Ketoconazole",
        "drug_class": "Azole antifungal",
        "mw": 531.43,
        "cyp": {
            "CYP3A4": {"inhibitor": "strong", "effect": "potent CYP3A4 inhibition"}
        },
        "pgx": [],
    },
    "paroxetine": {
        "name": "Paroxetine",
        "drug_class": "SSRI antidepressant",
        "mw": 329.37,
        "cyp": {
            "CYP2D6": {"inhibitor": "strong", "effect": "potent CYP2D6 inhibition"}
        },
        "pgx": [],
    },
    "bupropion": {
        "name": "Bupropion",
        "drug_class": "NDRI antidepressant / smoking-cessation aid",
        "mw": 239.31,
        "cyp": {
            "CYP2D6": {"inhibitor": "strong", "effect": "potent CYP2D6 inhibition"}
        },
        "pgx": [],
    },
    "amiodarone": {
        "name": "Amiodarone",
        "drug_class": "Class III antiarrhythmic",
        "mw": 645.31,
        "cyp": {
            "CYP2D6": {"inhibitor": "moderate", "effect": "moderate CYP2D6 inhibition"},
            "CYP3A4": {"inhibitor": "moderate", "effect": "moderate CYP3A4 inhibition"},
            "CYP2C9": {"inhibitor": "weak", "effect": "weak CYP2C9 inhibition"},
        },
        "pgx": [],
    },
    "diltiazem": {
        "name": "Diltiazem",
        "drug_class": "Non-dihydropyridine calcium-channel blocker",
        "mw": 414.52,
        "cyp": {
            "CYP3A4": {
                "substrate": "major",
                "inhibitor": "moderate",
                "effect": "CYP3A4-mediated metabolism with moderate CYP3A4 inhibition",
            }
        },
        "pgx": [],
    },
    "verapamil": {
        "name": "Verapamil",
        "drug_class": "Non-dihydropyridine calcium-channel blocker",
        "mw": 454.60,
        "cyp": {
            "CYP3A4": {
                "substrate": "major",
                "inhibitor": "moderate",
                "effect": "CYP3A4-mediated metabolism with moderate CYP3A4 inhibition",
            }
        },
        "pgx": [],
    },
    "rifampin": {
        "name": "Rifampin",
        "drug_class": "Rifamycin antibiotic",
        "mw": 822.94,
        "cyp": {
            "CYP3A4": {"inducer": "strong", "effect": "potent CYP3A4 induction"},
            "CYP2C19": {"inducer": "moderate", "effect": "moderate CYP2C19 induction"},
            "CYP2C9": {"inducer": "moderate", "effect": "moderate CYP2C9 induction"},
        },
        "pgx": [],
    },
    "clarithromycin": {
        "name": "Clarithromycin",
        "drug_class": "Macrolide antibiotic",
        "mw": 747.95,
        "cyp": {
            "CYP3A4": {"inhibitor": "strong", "effect": "potent CYP3A4 inhibition"}
        },
        "pgx": [],
    },
    "voriconazole": {
        "name": "Voriconazole",
        "drug_class": "Azole antifungal",
        "mw": 349.31,
        "cyp": {
            "CYP2C19": {
                "substrate": "major",
                "inhibitor": "strong",
                "effect": "CYP2C19-mediated metabolism with strong CYP2C19 inhibition",
                "note": "Exposure is highly sensitive to CYP2C19 phenotype.",
            },
            "CYP3A4": {"inhibitor": "moderate", "effect": "moderate CYP3A4 inhibition"},
        },
        "pgx": [
            {
                "gene": "CYP2C19",
                "phenotype": "Poor Metabolizer",
                "genotype": "*2/*2, *2/*3, *3/*3",
                "cpic_level": "A",
                "risk": "high",
                "title": "CYP2C19 Poor Metabolizer",
                "recommendation": "Consider an alternative antifungal not metabolized by CYP2C19; if voriconazole is used, reduce dose and monitor levels.",
                "actionability": "High",
                "variants": "*2, *3",
                "source": "CPIC CYP2C19-voriconazole guideline",
            }
        ],
    },
    "citalopram": {
        "name": "Citalopram",
        "drug_class": "SSRI antidepressant",
        "mw": 324.39,
        "cyp": {
            "CYP2C19": {"substrate": "major", "critical": True, "effect": "primary oxidative metabolism"},
            "CYP2D6": {"substrate": "minor", "effect": "minor oxidative metabolism"},
        },
        "pgx": [
            {
                "gene": "CYP2C19",
                "phenotype": "Poor Metabolizer",
                "genotype": "*2/*2, *2/*3, *3/*3",
                "cpic_level": "A",
                "risk": "moderate",
                "title": "CYP2C19 Poor Metabolizer",
                "recommendation": "Reduce the citalopram dose by 50% or select an alternative SSRI; do not exceed 20 mg/day.",
                "actionability": "High",
                "variants": "*2, *3",
                "source": "CPIC CYP2C19-SSRIs guideline",
            }
        ],
    },
    "escitalopram": {
        "name": "Escitalopram",
        "drug_class": "SSRI antidepressant",
        "mw": 324.39,
        "cyp": {
            "CYP2C19": {"substrate": "major", "critical": True, "effect": "primary oxidative metabolism"},
            "CYP2D6": {"substrate": "minor", "effect": "minor oxidative metabolism"},
        },
        "pgx": [
            {
                "gene": "CYP2C19",
                "phenotype": "Poor Metabolizer",
                "genotype": "*2/*2, *2/*3, *3/*3",
                "cpic_level": "A",
                "risk": "moderate",
                "title": "CYP2C19 Poor Metabolizer",
                "recommendation": "Reduce the escitalopram dose by 50% or select an alternative SSRI; do not exceed 10 mg/day.",
                "actionability": "High",
                "variants": "*2, *3",
                "source": "CPIC CYP2C19-SSRIs guideline",
            }
        ],
    },
    "codeine": {
        "name": "Codeine",
        "drug_class": "Opioid prodrug analgesic",
        "mw": 299.36,
        "prodrug": True,
        "cyp": {
            "CYP2D6": {
                "substrate": "major",
                "critical": True,
                "effect": "bioactivation to morphine",
                "note": "CYP2D6 phenotype strongly affects morphine formation.",
            },
            "CYP3A4": {"substrate": "minor", "effect": "minor oxidative metabolism"},
        },
        "pgx": [
            {
                "gene": "CYP2D6",
                "phenotype": "Ultrarapid Metabolizer",
                "genotype": "*1/*1xN, *2/*2xN",
                "cpic_level": "A",
                "risk": "high",
                "title": "CYP2D6 Ultrarapid Metabolizer",
                "recommendation": "Avoid codeine; ultrarapid metabolism can cause life-threatening respiratory depression.",
                "actionability": "High",
                "variants": "gene duplication",
                "source": "CPIC CYP2D6-opioids guideline",
            },
            {
                "gene": "CYP2D6",
                "phenotype": "Poor Metabolizer",
                "genotype": "*4/*4, *3/*4, *5/*5",
                "cpic_level": "A",
                "risk": "moderate",
                "title": "CYP2D6 Poor Metabolizer",
                "recommendation": "Avoid codeine; poor metabolizers may have inadequate analgesia.",
                "actionability": "High",
                "variants": "*3, *4, *5, *6",
                "source": "CPIC CYP2D6-opioids guideline",
            },
        ],
    },
    "tramadol": {
        "name": "Tramadol",
        "drug_class": "Opioid analgesic",
        "mw": 263.38,
        "prodrug": True,
        "cyp": {
            "CYP2D6": {
                "substrate": "major",
                "critical": True,
                "effect": "bioactivation to O-desmethyltramadol",
                "note": "CYP2D6 phenotype affects analgesia and toxicity.",
            },
            "CYP3A4": {"substrate": "minor", "effect": "minor oxidative metabolism"},
        },
        "pgx": [
            {
                "gene": "CYP2D6",
                "phenotype": "Poor Metabolizer",
                "genotype": "*4/*4, *3/*4, *5/*5",
                "cpic_level": "A",
                "risk": "moderate",
                "title": "CYP2D6 Poor Metabolizer",
                "recommendation": "Avoid tramadol; reduced analgesia is expected, and ultrarapid metabolizers are at risk of toxicity.",
                "actionability": "High",
                "variants": "*3, *4, *5, *6",
                "source": "CPIC CYP2D6-opioids guideline",
            }
        ],
    },
    "tamoxifen": {
        "name": "Tamoxifen",
        "drug_class": "Selective estrogen receptor modulator",
        "mw": 371.51,
        "prodrug": True,
        "cyp": {
            "CYP2D6": {
                "substrate": "major",
                "critical": True,
                "effect": "bioactivation to endoxifen",
                "note": "Strong CYP2D6 inhibitors reduce endoxifen exposure.",
            },
            "CYP3A4": {"substrate": "minor", "effect": "minor oxidative metabolism"},
        },
        "pgx": [
            {
                "gene": "CYP2D6",
                "phenotype": "Poor Metabolizer",
                "genotype": "*4/*4, *3/*4, *5/*5",
                "cpic_level": "A",
                "risk": "moderate",
                "title": "CYP2D6 Poor Metabolizer",
                "recommendation": "Consider an aromatase inhibitor for postmenopausal patients; avoid strong CYP2D6 inhibitors.",
                "actionability": "High",
                "variants": "*3, *4, *5, *6",
                "source": "CPIC CYP2D6-tamoxifen guideline",
            }
        ],
    },
    "phenytoin": {
        "name": "Phenytoin",
        "drug_class": "Hydantoin anticonvulsant",
        "mw": 252.27,
        "cyp": {
            "CYP2C9": {
                "substrate": "major",
                "critical": True,
                "effect": "primary oxidative metabolism",
                "note": "Narrow therapeutic index; CYP2C9 inhibitors increase toxicity risk.",
            },
            "CYP3A4": {"inducer": "moderate", "effect": "moderate CYP3A4 induction"},
        },
        "pgx": [
            {
                "gene": "CYP2C9",
                "phenotype": "Poor Metabolizer",
                "genotype": "*2/*2, *2/*3, *3/*3",
                "cpic_level": "A",
                "risk": "high",
                "title": "CYP2C9 Poor Metabolizer",
                "recommendation": "Reduce the phenytoin dose by 25-50% and monitor serum levels.",
                "actionability": "High",
                "variants": "*2, *3",
                "source": "CPIC phenytoin guideline",
            }
        ],
    },
    "celecoxib": {
        "name": "Celecoxib",
        "drug_class": "COX-2 selective NSAID",
        "mw": 381.37,
        "cyp": {
            "CYP2C9": {"substrate": "major", "effect": "primary oxidative metabolism"}
        },
        "pgx": [
            {
                "gene": "CYP2C9",
                "phenotype": "Poor Metabolizer",
                "genotype": "*2/*2, *2/*3, *3/*3",
                "cpic_level": "A",
                "risk": "moderate",
                "title": "CYP2C9 Poor Metabolizer",
                "recommendation": "Use the lowest effective celecoxib dose and monitor for GI and renal adverse effects.",
                "actionability": "Moderate",
                "variants": "*2, *3",
                "source": "CPIC NSAID guideline",
            }
        ],
    },
    "carbamazepine": {
        "name": "Carbamazepine",
        "drug_class": "Anticonvulsant / mood stabilizer",
        "mw": 236.27,
        "cyp": {
            "CYP3A4": {
                "substrate": "major",
                "inducer": "strong",
                "effect": "CYP3A4-mediated metabolism with strong autoinduction",
                "note": "Strong CYP3A4 inducer after autoinduction.",
            }
        },
        "pgx": [
            {
                "gene": "HLA-B",
                "phenotype": "HLA-B*15:02 Positive",
                "genotype": "HLA-B*15:02 carrier",
                "cpic_level": "A",
                "risk": "high",
                "title": "HLA-B*15:02 Risk Allele",
                "recommendation": "Avoid carbamazepine; carriers are at risk of Stevens-Johnson syndrome and toxic epidermal necrolysis.",
                "actionability": "High",
                "variants": "HLA-B*15:02",
                "source": "CPIC carbamazepine guideline",
            }
        ],
    },
    "allopurinol": {
        "name": "Allopurinol",
        "drug_class": "Xanthine oxidase inhibitor",
        "mw": 136.09,
        "cyp": {},
        "pgx": [
            {
                "gene": "HLA-B",
                "phenotype": "HLA-B*58:01 Positive",
                "genotype": "HLA-B*58:01 carrier",
                "cpic_level": "A",
                "risk": "high",
                "title": "HLA-B*58:01 Risk Allele",
                "recommendation": "Avoid allopurinol unless benefit outweighs risk; consider febuxostat.",
                "actionability": "High",
                "variants": "HLA-B*58:01",
                "source": "CPIC allopurinol guideline",
            }
        ],
    },
    "azathioprine": {
        "name": "Azathioprine",
        "drug_class": "Thiopurine immunosuppressant",
        "mw": 277.27,
        "cyp": {},
        "pgx": [
            {
                "gene": "TPMT/NUDT15",
                "phenotype": "Decreased Metabolizer",
                "genotype": "TPMT or NUDT15 variant",
                "cpic_level": "A",
                "risk": "high",
                "title": "TPMT / NUDT15 Decreased Function",
                "recommendation": "Reduce the starting dose or use an alternative; monitor CBC closely.",
                "actionability": "High",
                "variants": "TPMT, NUDT15",
                "source": "CPIC thiopurine guideline",
            }
        ],
    },
    "fluorouracil": {
        "name": "Fluorouracil",
        "drug_class": "Pyrimidine antimetabolite",
        "mw": 130.08,
        "cyp": {},
        "pgx": [
            {
                "gene": "DPYD",
                "phenotype": "Decreased Metabolizer",
                "genotype": "DPYD variant",
                "cpic_level": "A",
                "risk": "high",
                "title": "DPYD Decreased Function",
                "recommendation": "Reduce the dose or avoid fluoropyrimidines; deficient patients are at risk of severe toxicity.",
                "actionability": "High",
                "variants": "DPYD",
                "source": "CPIC fluoropyrimidine guideline",
            }
        ],
    },
    "abacavir": {
        "name": "Abacavir",
        "drug_class": "Nucleoside reverse-transcriptase inhibitor",
        "mw": 286.33,
        "cyp": {},
        "pgx": [
            {
                "gene": "HLA-B",
                "phenotype": "HLA-B*57:01 Positive",
                "genotype": "HLA-B*57:01 carrier",
                "cpic_level": "A",
                "risk": "high",
                "title": "HLA-B*57:01 Risk Allele",
                "recommendation": "Do not use abacavir; carriers are at risk of a severe hypersensitivity reaction.",
                "actionability": "High",
                "variants": "HLA-B*57:01",
                "source": "CPIC abacavir guideline",
            }
        ],
    },
}

ALIASES = {
    "clopidogrel bisulfate": "clopidogrel",
    "warfarin sodium": "warfarin",
    "metoprolol succinate": "metoprolol",
    "metoprolol tartrate": "metoprolol",
    "omeprazole magnesium": "omeprazole",
    "esomeprazole magnesium": "esomeprazole",
    "osimertinib mesylate": "osimertinib",
    "phenytoin sodium": "phenytoin",
    "allopurinol sodium": "allopurinol",
    "5 fluorouracil": "fluorouracil",
    "5-fluorouracil": "fluorouracil",
}

RECOMMENDATIONS: dict[tuple[str, str, str], str] = {
    ("CYP2C19", "clopidogrel", "inhibitor"): "Avoid omeprazole/esomeprazole; prefer pantoprazole or famotidine. Consider prasugrel or ticagrelor if antiplatelet potency is critical.",
    ("CYP2C19", "clopidogrel", "inducer"): "Monitor antiplatelet response; strong CYP2C19 inducers may alter clopidogrel activation.",
    ("CYP2C19", "voriconazole", "inhibitor"): "Reduce the voriconazole dose and monitor plasma levels and toxicity.",
    ("CYP2C19", "citalopram", "inhibitor"): "Cap citalopram at 20 mg/day and monitor QTc.",
    ("CYP2C19", "escitalopram", "inhibitor"): "Cap escitalopram at 10 mg/day and monitor QTc.",
    ("CYP2C19", "omeprazole", "inhibitor"): "Monitor for omeprazole toxicity; consider a 50% dose reduction for chronic therapy.",
    ("CYP2C19", "phenytoin", "inhibitor"): "Monitor phenytoin levels and reduce the dose if toxicity develops.",
    ("CYP2D6", "metoprolol", "inhibitor"): "Reduce the metoprolol dose or choose bisoprolol/atenolol; monitor heart rate and blood pressure.",
    ("CYP2D6", "codeine", "inhibitor"): "Avoid codeine; use a non-CYP2D6 opioid.",
    ("CYP2D6", "tramadol", "inhibitor"): "Avoid tramadol; use an alternative analgesic.",
    ("CYP2D6", "tamoxifen", "inhibitor"): "Avoid strong CYP2D6 inhibitors; consider an aromatase inhibitor for postmenopausal patients.",
    ("CYP2C9", "warfarin", "inhibitor"): "Monitor INR closely and reduce the warfarin dose as needed.",
    ("CYP2C9", "phenytoin", "inhibitor"): "Monitor phenytoin levels and reduce the dose as needed.",
    ("CYP2C9", "celecoxib", "inhibitor"): "Use the lowest effective celecoxib dose and monitor renal and GI effects.",
    ("CYP3A4", "simvastatin", "inhibitor"): "Avoid strong CYP3A4 inhibitors with simvastatin; switch to pravastatin/rosuvastatin or cap simvastatin at 20 mg.",
    ("CYP3A4", "simvastatin", "inducer"): "Strong CYP3A4 inducers reduce simvastatin exposure; choose an alternative statin.",
    ("CYP3A4", "gefitinib", "inhibitor"): "Avoid strong CYP3A4 inhibitors and monitor for gefitinib toxicity.",
    ("CYP3A4", "gefitinib", "inducer"): "Avoid strong CYP3A4 inducers; gefitinib exposure and efficacy may fall.",
    ("CYP3A4", "osimertinib", "inhibitor"): "Avoid strong CYP3A4 inhibitors and monitor for osimertinib toxicity and QTc changes.",
    ("CYP3A4", "osimertinib", "inducer"): "Avoid strong CYP3A4 inducers; use the label dose increase only with close monitoring.",
    ("CYP3A4", "diltiazem", "inhibitor"): "Monitor blood pressure and heart rate; consider a lower diltiazem dose.",
    ("CYP3A4", "verapamil", "inhibitor"): "Monitor blood pressure and heart rate; consider a lower verapamil dose.",
}

PRESETS = [
    {
        "id": "clopidogrel-poly",
        "label": "Clopidogrel + PPI + cardiometabolic",
        "target": "Clopidogrel",
        "co_meds": ["Omeprazole", "Metoprolol", "Simvastatin", "Fluconazole"],
        "note": "Post-PCI antiplatelet therapy with a CYP2C19-inhibiting PPI and common cardiometabolic co-medications.",
    },
    {
        "id": "warfarin-poly",
        "label": "Warfarin polypharmacy",
        "target": "Warfarin",
        "co_meds": ["Omeprazole", "Simvastatin", "Amiodarone"],
        "note": "Anticoagulation with CYP2C9 and VKORC1 risk plus a CYP2C9/3A4 inhibitor.",
    },
    {
        "id": "gefitinib-cyp3a4",
        "label": "Gefitinib + CYP3A4 inhibition",
        "target": "Gefitinib",
        "co_meds": ["Fluconazole", "Omeprazole", "Simvastatin"],
        "note": "EGFR TKI exposure risk when a moderate CYP3A4 inhibitor is co-prescribed.",
    },
    {
        "id": "osimertinib-induction",
        "label": "Osimertinib + CYP3A4 induction",
        "target": "Osimertinib",
        "co_meds": ["Rifampin", "Omeprazole", "Simvastatin"],
        "note": "Third-generation EGFR TKI with a strong CYP3A4 inducer that can reduce efficacy.",
    },
]

_SEVERITY_ORDER = {"high": 0, "moderate": 1, "low": 2, "none": 3}


def normalize_name(name: str) -> str:
    key = re.sub(r"[^a-z0-9]+", " ", str(name or "").lower()).strip()
    if not key:
        return ""
    if key in DRUGS:
        return key
    if key in ALIASES:
        return ALIASES[key]
    first = key.split(" ")[0]
    if first in DRUGS:
        return first
    return key


def profile(name: str) -> dict[str, Any]:
    key = normalize_name(name)
    entry = DRUGS.get(key)
    if not entry:
        display = str(name or "").strip() or "Unknown drug"
        return {
            "key": key,
            "name": display[:80].title(),
            "known": False,
            "drug_class": "No curated CYP450/PGx data",
            "mw": None,
            "prodrug": False,
            "cyp": {},
            "pgx": [],
        }
    return {"key": key, "known": True, **copy.deepcopy(entry)}


def available_drugs() -> list[dict[str, Any]]:
    return [
        {
            "key": key,
            "name": entry["name"],
            "drug_class": entry["drug_class"],
            "mw": entry["mw"],
            "pgx_count": len(entry.get("pgx") or []),
        }
        for key, entry in sorted(DRUGS.items(), key=lambda item: item[1]["name"])
    ]


def _role_label(substrate: str | None, inhibitor: str | None, inducer: str | None) -> tuple[str, str]:
    if inhibitor == "strong":
        return "high", "HIGH - Strong inhibitor"
    if inducer == "strong":
        return "high", "HIGH - Strong inducer"
    if substrate == "major":
        return "high", "HIGH - Major substrate"
    if inhibitor == "moderate":
        return "moderate", "MOD - Moderate inhibitor"
    if inducer == "moderate":
        return "moderate", "MOD - Moderate inducer"
    if substrate == "minor":
        return "low", "LOW - Minor substrate"
    if inhibitor == "weak":
        return "low", "LOW - Weak inhibitor"
    return "none", "LOW / Safe"


def _cell(enzyme: str, entry: dict[str, Any]) -> dict[str, Any]:
    substrate = entry.get("substrate")
    inhibitor = entry.get("inhibitor")
    inducer = entry.get("inducer")
    roles = [
        {"role": role, "strength": strength}
        for role, strength in (
            ("substrate", substrate),
            ("inhibitor", inhibitor),
            ("inducer", inducer),
        )
        if strength
    ]
    if not roles:
        return {
            "enzyme": enzyme,
            "severity": "none",
            "label": "LOW / Safe",
            "short": "LOW",
            "roles": [],
            "detail": "No curated interaction at this enzyme.",
        }
    severity, label = _role_label(substrate, inhibitor, inducer)
    detail_parts = [part for part in (entry.get("effect"), entry.get("note")) if part]
    return {
        "enzyme": enzyme,
        "severity": severity,
        "label": label,
        "short": {"high": "HIGH", "moderate": "MOD", "low": "LOW"}.get(severity, "LOW"),
        "roles": roles,
        "detail": " ".join(detail_parts) if detail_parts else label,
    }


def build_matrix(names: list[str]) -> list[dict[str, Any]]:
    rows = []
    for raw in names:
        item = profile(raw)
        rows.append(
            {
                "drug": item["name"],
                "key": item["key"],
                "known": item["known"],
                "drug_class": item["drug_class"],
                "mw": item["mw"],
                "prodrug": bool(item.get("prodrug")),
                "cells": [_cell(enzyme, item.get("cyp", {}).get(enzyme, {})) for enzyme in ENZYMES],
            }
        )
    return rows


def _pair_severity(substrate: str, action: str, strength: str, critical: bool = False) -> str:
    if action == "inhibitor":
        if strength == "strong":
            if critical:
                return "high"
            return "moderate" if substrate == "major" else "low"
        if strength == "moderate":
            if critical:
                return "high"
            return "moderate" if substrate == "major" else "low"
        return "low"
    if strength == "strong":
        return "high" if (critical or substrate == "major") else "moderate"
    if strength == "moderate":
        return "high" if critical else "moderate"
    return "low"


def _effect_sentence(victim: dict[str, Any], action: str) -> str:
    if action == "inhibitor":
        if victim.get("prodrug"):
            return f"Reduced {victim['name']} activation and lower active-metabolite exposure."
        return f"Increased {victim['name']} exposure and toxicity risk."
    if victim.get("prodrug"):
        return f"Increased {victim['name']} activation and active-metabolite exposure."
    return f"Reduced {victim['name']} exposure and efficacy."


def find_conflicts(names: list[str]) -> list[dict[str, Any]]:
    profiles = [profile(name) for name in names]
    conflicts: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str, str]] = set()

    for i in range(len(profiles)):
        for j in range(i + 1, len(profiles)):
            first, second = profiles[i], profiles[j]
            for enzyme in ENZYMES:
                first_entry = first.get("cyp", {}).get(enzyme, {})
                second_entry = second.get("cyp", {}).get(enzyme, {})
                for victim, perpetrator, victim_entry, perp_entry in (
                    (first, second, first_entry, second_entry),
                    (second, first, second_entry, first_entry),
                ):
                    substrate = victim_entry.get("substrate")
                    if not substrate:
                        continue
                    for action in ("inhibitor", "inducer"):
                        strength = perp_entry.get(action)
                        if not strength:
                            continue
                        severity = _pair_severity(
                            substrate,
                            action,
                            strength,
                            critical=bool(victim_entry.get("critical")),
                        )
                        if severity == "low":
                            continue
                        key = (enzyme, victim["key"], perpetrator["key"], action)
                        if key in seen:
                            continue
                        seen.add(key)
                        recommendation = RECOMMENDATIONS.get((enzyme, victim["key"], action))
                        if not recommendation:
                            if action == "inhibitor":
                                recommendation = f"Monitor for increased {victim['name']} exposure or toxicity; consider a non-interacting alternative."
                            else:
                                recommendation = f"Monitor for reduced {victim['name']} efficacy; consider a non-inducing alternative."
                        conflicts.append(
                            {
                                "id": f"{victim['key']}+{perpetrator['key']}:{enzyme}:{action}",
                                "enzyme": enzyme,
                                "severity": severity,
                                "victim": victim["name"],
                                "perpetrator": perpetrator["name"],
                                "drugs": [victim["name"], perpetrator["name"]],
                                "action": action,
                                "mechanism": (
                                    f"{perpetrator['name']} {'inhibits' if action == 'inhibitor' else 'induces'} "
                                    f"{enzyme}; {victim['name']} is a {substrate} {enzyme} substrate."
                                ),
                                "effect": _effect_sentence(victim, action),
                                "recommendation": recommendation,
                                "source": "Curated CYP450 table (FDA labels, CPIC, ClinPGx)",
                            }
                        )

    conflicts.sort(key=lambda item: (_SEVERITY_ORDER[item["severity"]], item["enzyme"], item["victim"]))
    return conflicts


def pgx_alerts(names: list[str]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for raw in names:
        item = profile(raw)
        for alert in item.get("pgx") or []:
            key = (item["key"], alert.get("gene", ""), alert.get("genotype", ""))
            if key in seen:
                continue
            seen.add(key)
            alerts.append(
                {
                    **copy.deepcopy(alert),
                    "drug": item["name"],
                    "drug_key": item["key"],
                    "known": item["known"],
                }
            )
    alerts.sort(key=lambda item: (0 if item.get("risk") == "high" else 1, item.get("gene", ""), item.get("drug", "")))
    return alerts


def summarize(names: list[str], conflicts: list[dict[str, Any]] | None = None, alerts: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    conflicts = conflicts if conflicts is not None else find_conflicts(names)
    alerts = alerts if alerts is not None else pgx_alerts(names)
    high = sum(1 for item in conflicts if item["severity"] == "high")
    moderate = sum(1 for item in conflicts if item["severity"] == "moderate")
    high_alerts = sum(1 for item in alerts if item.get("risk") == "high")
    if high or high_alerts:
        risk_level = "high"
    elif moderate or alerts:
        risk_level = "moderate"
    else:
        risk_level = "low"
    return {
        "risk_level": risk_level,
        "conflict_count": len(conflicts),
        "high_conflicts": high,
        "moderate_conflicts": moderate,
        "pgx_count": len(alerts),
        "high_pgx_alerts": high_alerts,
        "genes": sorted({item.get("gene", "") for item in alerts if item.get("gene")}),
        "known_drugs": sum(1 for name in names if profile(name)["known"]),
        "drug_count": len(names),
    }


def get_presets() -> list[dict[str, Any]]:
    presets = []
    for preset in PRESETS:
        item = copy.deepcopy(preset)
        item["drugs"] = [item["target"], *item["co_meds"]]
        item["target_profile"] = {
            key: profile(item["target"])[key]
            for key in ("key", "name", "drug_class", "mw", "known")
        }
        presets.append(item)
    return presets


def build_llm_prompt(
    names: list[str],
    matrix: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    alerts: list[dict[str, Any]],
    summary: dict[str, Any],
) -> str:
    lines = [
        "Patient co-medications: " + ", ".join(item["drug"] for item in matrix) + ".",
        f"Curated risk summary: {summary['high_conflicts']} high and {summary['moderate_conflicts']} moderate CYP450 conflicts; "
        f"{summary['pgx_count']} CPIC gene alerts across {', '.join(summary['genes']) or 'no genes'}.",
    ]
    if conflicts:
        lines.append("CYP450 conflicts (highest first):")
        for item in conflicts[:6]:
            lines.append(
                f"- {item['severity'].upper()}: {item['perpetrator']} {item['action']} {item['enzyme']} -> "
                f"{item['victim']}. {item['effect']} Recommendation: {item['recommendation']}"
            )
    else:
        lines.append("No curated CYP450 conflicts were found for this combination.")
    if alerts:
        lines.append("CPIC pharmacogenomic alerts:")
        for item in alerts[:6]:
            lines.append(
                f"- {item['drug']} / {item['gene']} {item['phenotype']} ({item['genotype']}, "
                f"CPIC Level {item['cpic_level']}): {item['recommendation']}"
            )
    else:
        lines.append("No CPIC alerts were found in the curated knowledge base.")
    lines.append(
        "Write a concise clinical pharmacology safety summary in 4-6 sentences. "
        "Cover (1) the single highest-risk interaction and its mechanism, "
        "(2) the pharmacogenomic implication, (3) concrete management options, and "
        "(4) one limitation of a curated knowledge base. Use only the supplied data; "
        "do not invent measurements, citations, or diagnoses. End with a one-line "
        "research-demo disclaimer."
    )
    return " ".join(lines)
