"""Public bio-API clients: ChEMBL, PubMed E-utilities and RCSB PDB.

All responses are cached under data/cache/api/ with a namespace-specific TTL so
demo clicks do not hammer public endpoints. Every function returns a structured
dict and never raises for a network/API failure; callers show a graceful notice.
"""

from __future__ import annotations

import hashlib
import json
import os
import statistics
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable

import requests

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_ROOT = Path(os.getenv("CACHE_DIR", REPO_ROOT / "data" / "cache"))
API_CACHE = CACHE_ROOT / "api"
PRESET_DIR = REPO_ROOT / "data" / "presets"

USER_AGENT = "BioForgeAI/1.0 (computational biology research demo)"
CHEMBL_BASE = "https://www.ebi.ac.uk/chembl/api/data"
NCBI_EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
RCSB_FILES = "https://files.rcsb.org/download"

CHEMBL_TTL_S = 7 * 24 * 3600
PUBMED_TTL_S = 30 * 24 * 3600
PDB_TTL_S = 30 * 24 * 3600


def _cache_file(namespace: str, key: str) -> Path:
    folder = API_CACHE / namespace
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()
    return folder / f"{digest}.json"


def _read_cache(path: Path, ttl_s: float) -> dict[str, Any] | None:
    if not path.exists():
        return None
    if ttl_s > 0 and (time.time() - path.stat().st_mtime) > ttl_s:
        return None
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def _write_cache(path: Path, payload: dict[str, Any]) -> None:
    try:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), "utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


def cached_call(
    namespace: str,
    key: str,
    producer: Callable[[], dict[str, Any]],
    ttl_s: float,
) -> dict[str, Any]:
    path = _cache_file(namespace, key)
    hit = _read_cache(path, ttl_s)
    if hit is not None:
        hit = dict(hit)
        hit["cached"] = True
        return hit
    result = producer()
    result["cached"] = False
    if result.get("ok"):
        _write_cache(path, result)
    else:
        stale = _read_cache(path, 0)
        if stale is not None:
            stale = dict(stale)
            stale["cached"] = True
            stale["stale"] = True
            stale["warning"] = result.get("error", "live request failed; using stale cache")
            return stale
    return result


def _get_json(url: str, params: dict[str, Any] | None = None, timeout: float = 25.0) -> dict[str, Any]:
    response = requests.get(
        url,
        params=params,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()


def _to_nm(value: float, units: str) -> float | None:
    unit = (units or "").strip().lower().replace("µ", "u")
    if unit in ("nm", "nanomolar"):
        return value
    if unit in ("um", "micromolar"):
        return value * 1000.0
    if unit in ("mm", "millimolar"):
        return value * 1_000_000.0
    if unit in ("pm", "picomolar"):
        return value / 1000.0
    return None


def chembl_target_context(target_name: str = "EGFR") -> dict[str, Any]:
    """Resolve a target and summarise its ChEMBL IC50 bioactivity context."""
    key = f"target:{target_name.strip().lower()}"

    def produce() -> dict[str, Any]:
        try:
            search = _get_json(
                f"{CHEMBL_BASE}/target/search",
                params={"q": target_name, "format": "json", "limit": 10},
            )
            targets = search.get("targets") or []
            if not targets:
                return {"ok": False, "target": target_name, "error": "ChEMBL returned no targets"}

            def rank(t: dict[str, Any]) -> tuple[int, int]:
                single = 1 if t.get("target_type") == "SINGLE PROTEIN" else 0
                human = 1 if t.get("organism") == "Homo sapiens" else 0
                return (single + human, 1 if t.get("pref_name") else 0)

            target = sorted(targets, key=rank, reverse=True)[0]
            target_id = target.get("target_chembl_id")

            activities = _get_json(
                f"{CHEMBL_BASE}/activity",
                params={
                    "target_chembl_id": target_id,
                    "standard_type": "IC50",
                    "format": "json",
                    "limit": 500,
                    "only": "standard_value,standard_units,pchembl_value",
                },
            )
            rows = activities.get("activities") or []
            values: list[float] = []
            pchembl: list[float] = []
            for row in rows:
                raw = row.get("standard_value")
                if raw in (None, ""):
                    continue
                try:
                    value = float(raw)
                except (TypeError, ValueError):
                    continue
                nm = _to_nm(value, str(row.get("standard_units") or ""))
                if nm is not None and nm > 0:
                    values.append(nm)
                p = row.get("pchembl_value")
                if p not in (None, ""):
                    try:
                        pchembl.append(float(p))
                    except (TypeError, ValueError):
                        pass

            return {
                "ok": True,
                "target": target_name,
                "target_chembl_id": target_id,
                "pref_name": target.get("pref_name"),
                "organism": target.get("organism"),
                "target_type": target.get("target_type"),
                "n_activities": len(values),
                "median_ic50_nm": round(statistics.median(values), 2) if values else None,
                "min_ic50_nm": round(min(values), 2) if values else None,
                "max_ic50_nm": round(max(values), 2) if values else None,
                "median_pchembl": round(statistics.median(pchembl), 2) if pchembl else None,
                "source": "ChEMBL",
                "url": f"https://www.ebi.ac.uk/chembl/target_report_card/{target_id}/",
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "target": target_name,
                "error": f"{type(exc).__name__}: {exc}"[:300],
                "source": "ChEMBL",
            }

    return cached_call("chembl", key, produce, CHEMBL_TTL_S)


def _xml_text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return " ".join("".join(element.itertext()).split())


def _parse_pubmed_xml(xml_text: str) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_text)
    papers: list[dict[str, Any]] = []
    for article in root.findall(".//PubmedArticle"):
        citation = article.find("MedlineCitation")
        if citation is None:
            continue
        pmid = _xml_text(citation.find("PMID"))
        art = citation.find("Article")
        if art is None:
            continue
        title = _xml_text(art.find("ArticleTitle"))
        abstract_parts = []
        for part in art.findall("Abstract/AbstractText"):
            label = part.attrib.get("Label")
            text = _xml_text(part)
            if text:
                abstract_parts.append(f"{label}: {text}" if label else text)
        journal = _xml_text(art.find("Journal/Title"))
        year = _xml_text(art.find("Journal/JournalIssue/PubDate/Year"))
        if not year:
            year = _xml_text(art.find("Journal/JournalIssue/PubDate/MedlineDate"))[:4]
        authors = []
        for author in art.findall("AuthorList/Author")[:4]:
            last = _xml_text(author.find("LastName"))
            fore = _xml_text(author.find("ForeName"))
            if last:
                authors.append(f"{last} {fore[:1]}".strip())
        papers.append(
            {
                "pmid": pmid,
                "title": title,
                "abstract": " ".join(abstract_parts)[:1800],
                "journal": journal,
                "year": year,
                "authors": authors,
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            }
        )
    return papers


def pubmed_search(terms: str | list[str], retmax: int = 2) -> dict[str, Any]:
    """Search PubMed and return titles, abstracts and PMIDs."""
    if isinstance(terms, list):
        query = " AND ".join(t.strip() for t in terms if t and t.strip())
    else:
        query = (terms or "").strip()
    retmax = max(1, min(int(retmax), 5))
    key = f"pubmed:{query.lower()}:{retmax}"

    def produce() -> dict[str, Any]:
        try:
            search = _get_json(
                f"{NCBI_EUTILS}/esearch.fcgi",
                params={
                    "db": "pubmed",
                    "term": query,
                    "retmode": "json",
                    "retmax": retmax,
                    "sort": "relevance",
                    "tool": "bioforge_ai",
                },
            )
            ids = ((search.get("esearchresult") or {}).get("idlist") or [])[:retmax]
            if not ids:
                return {"ok": True, "query": query, "count": 0, "papers": [], "source": "PubMed"}
            response = requests.get(
                f"{NCBI_EUTILS}/efetch.fcgi",
                params={
                    "db": "pubmed",
                    "id": ",".join(ids),
                    "retmode": "xml",
                    "tool": "bioforge_ai",
                },
                headers={"User-Agent": USER_AGENT},
                timeout=25,
            )
            response.raise_for_status()
            papers = _parse_pubmed_xml(response.text)
            return {
                "ok": True,
                "query": query,
                "count": len(papers),
                "papers": papers,
                "source": "PubMed",
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "query": query,
                "count": 0,
                "papers": [],
                "error": f"{type(exc).__name__}: {exc}"[:300],
                "source": "PubMed",
            }

    return cached_call("pubmed", key, produce, PUBMED_TTL_S)


def fetch_pdb(pdb_id: str = "2ITY", save_preset: bool = True) -> dict[str, Any]:
    """Download a PDB structure, optionally saving it under data/presets/."""
    pdb_id = (pdb_id or "").strip().upper()
    if not pdb_id or len(pdb_id) < 4:
        return {"ok": False, "pdb_id": pdb_id, "error": "invalid PDB id"}
    preset_path = PRESET_DIR / f"{pdb_id.lower()}.pdb"
    if preset_path.exists():
        text = preset_path.read_text("utf-8", errors="replace")
        if "ATOM" in text:
            return {"ok": True, "pdb_id": pdb_id, "pdb": text, "path": str(preset_path), "cached": True}

    key = f"pdb:{pdb_id}"

    def produce() -> dict[str, Any]:
        try:
            response = requests.get(
                f"{RCSB_FILES}/{pdb_id}.pdb",
                headers={"User-Agent": USER_AGENT},
                timeout=30,
            )
            response.raise_for_status()
            text = response.text
            if "ATOM" not in text:
                return {"ok": False, "pdb_id": pdb_id, "error": "download has no ATOM records"}
            if save_preset:
                PRESET_DIR.mkdir(parents=True, exist_ok=True)
                preset_path.write_text(text, "utf-8")
            return {
                "ok": True,
                "pdb_id": pdb_id,
                "pdb": text,
                "path": str(preset_path) if save_preset else None,
                "source": "RCSB PDB",
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "pdb_id": pdb_id,
                "error": f"{type(exc).__name__}: {exc}"[:300],
                "source": "RCSB PDB",
            }

    return cached_call("pdb", key, produce, PDB_TTL_S)
