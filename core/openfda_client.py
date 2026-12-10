"""OpenFDA FAERS client with a 24-hour SHA-1 disk cache.

Only free, public endpoints are used. No API key is required; set
`OPENFDA_API_KEY` to raise the public rate limit. Every HTTP response is
cached for 24 hours under `data/cache/openfda/<sha1>.json`, so repeat views
of the same drug never re-hit OpenFDA.

The client returns a normalized payload for the Drug Safety studio:
top MedDRA reactions, total reports, serious/non-serious split, and a
proportional reporting ratio (PRR) for each top event. PRR is a
disproportionality signal, not evidence of causation.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests

log = logging.getLogger("bioforge.openfda")

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = Path(os.getenv("OPENFDA_CACHE_DIR", REPO_ROOT / "data" / "cache" / "openfda"))
CACHE_TTL_S = 24 * 60 * 60
BASE_URL = "https://api.fda.gov/drug/event.json"
TIMEOUT_S = 25.0
MAX_TOP_EVENTS = 10
USER_AGENT = "BioForge-AI/3.0 (research demo; openfda cache)"

_DRUG_RE = re.compile(r"[^A-Za-z0-9 .+\-_/']")
_WS_RE = re.compile(r"\s+")


def _clean(value: Any, max_len: int = 80) -> str:
    text = _DRUG_RE.sub(" ", str(value or "")).strip()
    return _WS_RE.sub(" ", text)[:max_len]


def _cache_path(key: str) -> Path:
    return CACHE_DIR / f"{key}.json"


def _read_cache(key: str, ttl_s: float | None = CACHE_TTL_S) -> dict[str, Any] | None:
    path = _cache_path(key)
    try:
        payload = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if ttl_s is not None:
        try:
            age = time.time() - float(payload.get("cached_at", 0))
        except (TypeError, ValueError):
            return None
        if age > ttl_s:
            return None
    return payload


def _write_cache(key: str, url: str, payload: dict[str, Any]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    target = _cache_path(key)
    tmp = target.with_suffix(".tmp")
    body = {"cached_at": time.time(), "url": url, "payload": payload}
    try:
        tmp.write_text(json.dumps(body), "utf-8")
        tmp.replace(target)
    except OSError as exc:  # cache must never break a live request
        log.warning("OpenFDA cache write failed: %s", exc)


def _query(params: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Return (payload, from_cache) for one OpenFDA query, cached by SHA-1."""
    query = dict(params)
    api_key = os.getenv("OPENFDA_API_KEY")
    if api_key:
        query["api_key"] = api_key
    url = f"{BASE_URL}?{urlencode(query)}"
    key = hashlib.sha1(url.encode("utf-8")).hexdigest()

    hit = _read_cache(key)
    if hit is not None:
        return hit.get("payload") or {}, True

    try:
        response = requests.get(url, timeout=TIMEOUT_S, headers={"User-Agent": USER_AGENT})
        if response.status_code == 404:
            payload: dict[str, Any] = {
                "results": [],
                "meta": {"results": {"total": 0}},
                "warning": "No matching FAERS reports.",
            }
        else:
            response.raise_for_status()
            payload = response.json()
        _write_cache(key, url, payload)
        return payload, False
    except requests.RequestException as exc:
        stale = _read_cache(key, ttl_s=None)
        if stale is not None:
            payload = dict(stale.get("payload") or {})
            payload["warning"] = f"Live OpenFDA request failed; using stale cache ({type(exc).__name__})."
            return payload, True
        raise RuntimeError(f"OpenFDA request failed: {type(exc).__name__}: {exc}") from exc


def _total(payload: dict[str, Any]) -> int:
    meta = payload.get("meta") or {}
    results_meta = meta.get("results") or {}
    if isinstance(results_meta, dict) and results_meta.get("total") is not None:
        try:
            return int(results_meta["total"])
        except (TypeError, ValueError):
            pass
    total = 0
    for row in payload.get("results") or []:
        if isinstance(row, dict):
            try:
                total += int(row.get("count") or 0)
            except (TypeError, ValueError):
                continue
    return total


def _event_total(term: str) -> tuple[int, bool]:
    payload, cached = _query(
        {
            "search": f'patient.reaction.reactionmeddrapt:"{_clean(term, 120)}"',
            "limit": 1,
        }
    )
    return _total(payload), cached


def cache_stats() -> dict[str, Any]:
    try:
        files = list(CACHE_DIR.glob("*.json"))
        size = sum(path.stat().st_size for path in files)
    except OSError:
        files, size = [], 0
    return {
        "entries": len(files),
        "size_kb": round(size / 1024, 1),
        "ttl_hours": CACHE_TTL_S // 3600,
        "path": str(CACHE_DIR),
    }


def fetch_faers(drug: str) -> dict[str, Any]:
    """Fetch and normalize FAERS data for one drug name.

    Returns a JSON-safe dict. Network failures are reported as `ok: False`
    instead of raising, so the studio can render an inline error state.
    """
    name = _clean(drug)
    if not name:
        raise ValueError("drug name must not be empty")

    search = (
        f'patient.drug.medicinalproduct:"{name}" OR '
        f'patient.drug.openfda.generic_name:"{name}"'
    )
    retrieved_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    try:
        top_payload, top_cached = _query(
            {
                "search": search,
                "count": "patient.reaction.reactionmeddrapt.exact",
                "limit": 25,
            }
        )
        total_payload, total_cached = _query({"search": search, "limit": 1})
        serious_payload, serious_cached = _query({"search": search, "count": "serious"})
        all_payload, all_cached = _query({"limit": 1})

        drug_total = _total(total_payload) or _total(serious_payload)
        all_total = _total(all_payload)

        raw_events: list[tuple[str, int]] = []
        for row in top_payload.get("results") or []:
            if not isinstance(row, dict):
                continue
            term = _clean(row.get("term"), 120)
            try:
                count = int(row.get("count") or 0)
            except (TypeError, ValueError):
                continue
            if term and count > 0:
                raw_events.append((term, count))
        raw_events = raw_events[:MAX_TOP_EVENTS]

        event_totals: dict[str, tuple[int, bool]] = {}
        if raw_events and drug_total > 0 and all_total > 0:
            with ThreadPoolExecutor(max_workers=4) as pool:
                futures = {pool.submit(_event_total, term): term for term, _ in raw_events}
                for future in as_completed(futures):
                    term = futures[future]
                    try:
                        event_totals[term] = future.result()
                    except Exception as exc:  # noqa: BLE001 - PRR is optional
                        log.warning("OpenFDA event total failed for %s: %s", term, exc)
                        event_totals[term] = (0, False)

        top_events: list[dict[str, Any]] = []
        cached_flags = [top_cached, total_cached, serious_cached, all_cached]
        for term, count in raw_events:
            event_total, event_cached = event_totals.get(term, (0, False))
            cached_flags.append(event_cached)
            expected = drug_total * (event_total / all_total) if all_total and event_total else 0.0
            prr = round(count / expected, 2) if expected > 0 else None
            top_events.append(
                {
                    "term": term,
                    "count": count,
                    "pct": round(100.0 * count / drug_total, 1) if drug_total else None,
                    "prr": prr,
                    "expected": round(expected, 1) if expected > 0 else None,
                    "signal": bool(prr is not None and prr >= 2.0),
                }
            )

        serious_counts: dict[int, int] = {}
        for row in serious_payload.get("results") or []:
            if not isinstance(row, dict):
                continue
            try:
                serious_counts[int(row.get("term"))] = int(row.get("count") or 0)
            except (TypeError, ValueError):
                continue
        serious = serious_counts.get(1, 0)
        non_serious = serious_counts.get(2, 0)
        known_serious = serious + non_serious
        serious_pct = round(100.0 * serious / known_serious, 1) if known_serious else None

        prr_values = [event["prr"] for event in top_events if event["prr"] is not None]
        top_prr = max(prr_values) if prr_values else None
        top_prr_event = next(
            (event["term"] for event in top_events if event["prr"] == top_prr),
            None,
        )
        if top_prr is None:
            risk_tier = "unknown"
        elif top_prr >= 2.0:
            risk_tier = "high"
        elif top_prr >= 1.0:
            risk_tier = "moderate"
        else:
            risk_tier = "low"

        return {
            "ok": True,
            "drug": name,
            "query": search,
            "total_reports": drug_total,
            "all_reports": all_total,
            "top_events": top_events,
            "serious": {
                "serious": serious,
                "non_serious": non_serious,
                "serious_pct": serious_pct,
            },
            "top_prr": top_prr,
            "top_prr_event": top_prr_event,
            "risk_tier": risk_tier,
            "source": "FDA FAERS via OpenFDA",
            "disclaimer": (
                "Spontaneous reporting data; PRR is a disproportionality signal, "
                "not proof of causation. Research demo, not medical advice."
            ),
            "cached": all(cached_flags) if cached_flags else False,
            "cache_ttl_hours": CACHE_TTL_S // 3600,
            "cache": cache_stats(),
            "retrieved_at": retrieved_at,
        }
    except Exception as exc:  # noqa: BLE001 - surface the failure in JSON
        log.warning("OpenFDA fetch failed for %s: %s", name, exc)
        return {
            "ok": False,
            "drug": name,
            "query": search,
            "total_reports": 0,
            "top_events": [],
            "serious": {"serious": 0, "non_serious": 0, "serious_pct": None},
            "top_prr": None,
            "top_prr_event": None,
            "risk_tier": "unknown",
            "source": "FDA FAERS via OpenFDA",
            "error": f"{type(exc).__name__}: {exc}"[:400],
            "cached": False,
            "cache_ttl_hours": CACHE_TTL_S // 3600,
            "cache": cache_stats(),
            "retrieved_at": retrieved_at,
        }
