"""One-page lab dossier combining contacts, ProtParam, analogs and provenance."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from core import rust_bridge

ROOT = Path(__file__).resolve().parents[1]
W, H = A4
M = 16 * mm

INK = colors.HexColor("#111113")
MUTED = colors.HexColor("#5b5b66")
LINE = colors.HexColor("#d9d9e0")
ACCENT = colors.HexColor("#4f46e5")
PANEL = colors.HexColor("#f6f6f9")

LAB_TITLES = {
    "hit-to-lead": "Hit-to-Lead Screening Dossier",
    "disease-triage": "Disease Triage Dossier",
    "mutation-docking": "Contact Inspector Dossier",
    "drug-safety": "Drug Safety Dossier",
}


def _clip(text: Any, limit: int = 90) -> str:
    value = str(text if text is not None else "").replace("\n", " ").strip()
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _preset() -> dict[str, Any]:
    bundle = json.loads((ROOT / "data" / "presets" / "contact_presets.json").read_text("utf-8"))
    return bundle["presets"].get("egfr_t790m") or next(iter(bundle["presets"].values()))


def _default_context(lab: str, ctx: dict[str, Any]) -> dict[str, Any]:
    context = dict(ctx)
    if lab == "mutation-docking":
        preset = _preset()
        context.setdefault("label", preset.get("label"))
        context.setdefault("pdb_id", preset.get("pdb_id"))
        context.setdefault("protein", preset.get("protein"))
        context.setdefault("mutation", preset.get("mutation"))
        context.setdefault("ligand", preset.get("ligand"))
        context.setdefault("contacts", preset.get("contacts", []))
        context.setdefault("summary", preset.get("summary", {}))
        context.setdefault("thresholds", preset.get("thresholds", {}))
        profile = rust_bridge.profile_protein("ATSPKANKEILDEAYVMASVDNPHVCRLLGICLTSTVQLITQLMPFGCLLDYVREHKDNIGSQYLLNWCVQIAKGMNYLEDRRLVHRDLAARNVLVKTPQH")
        context.setdefault("protparam", profile)
    elif lab == "drug-safety":
        context.setdefault("label", "Clopidogrel + Omeprazole")
        context.setdefault("pdb_id", "CYP2C19")
        context.setdefault("protein", "CYP2C19")
        context.setdefault("ligand", "Clopidogrel")
        context.setdefault("mutation", "WT")
        context.setdefault("contacts", [])
        context.setdefault("summary", {})
    elif lab == "hit-to-lead":
        context.setdefault("label", "Gefitinib · EGFR")
        context.setdefault("pdb_id", "2ITY")
        context.setdefault("protein", "EGFR")
        context.setdefault("ligand", "Gefitinib")
        context.setdefault("mutation", "WT")
        context.setdefault("contacts", [])
        context.setdefault("summary", {})
    else:
        context.setdefault("label", "Cardiometabolic risk")
        context.setdefault("pdb_id", "CVD")
        context.setdefault("protein", "Cardiovascular model")
        context.setdefault("ligand", "n/a")
        context.setdefault("mutation", "WT")
        context.setdefault("contacts", [])
        context.setdefault("summary", {})
    return context


def _wrap(c: canvas.Canvas, text: str, x: float, y: float, width: float, size: float, leading: float, color=INK, font="Helvetica") -> float:
    c.setFont(font, size)
    c.setFillColor(color)
    words = text.split()
    line = ""
    for word in words:
        candidate = (line + " " + word).strip()
        if c.stringWidth(candidate, font, size) <= width:
            line = candidate
            continue
        if line:
            c.drawString(x, y, line)
            y -= leading
        line = word
    if line:
        c.drawString(x, y, line)
        y -= leading
    return y


def build(lab: str, ctx: dict[str, Any]) -> tuple[bytes, str]:
    context = _default_context(lab, ctx)
    contacts = [row for row in context.get("contacts") or [] if isinstance(row, dict)]
    summary = context.get("summary") or {}
    protparam = context.get("protparam") or {}
    if not protparam.get("sequence"):
        protparam = rust_bridge.profile_protein("ATSPKANKEILDEAYVMASVDNPHVCRLLGICLTSTVQLITQLMPFGCLLDYVREHKDNIGSQYLLNWCVQIAKGMNYLEDRRLVHRDLAARNVLVKTPQH")
    receipt = rust_bridge.receipt(context, dataset=f"{LAB_TITLES.get(lab, lab)}:{context.get('pdb_id') or context.get('label')}")
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    filename = f"bioforge-onepage-{lab}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.pdf"

    path = ROOT / "data" / "cache" / f"onepage-{datetime.now(timezone.utc).timestamp()}.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(f"BioForge AI · {LAB_TITLES.get(lab, lab)}")
    c.setAuthor("BioForge AI")

    # Header band
    c.setFillColor(INK)
    c.rect(0, H - 34 * mm, W, 34 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(M, H - 14 * mm, "BIOFORGE AI · 1-PAGE LAB DOSSIER")
    c.setFont("Helvetica-Bold", 20)
    c.drawString(M, H - 23 * mm, LAB_TITLES.get(lab, lab))
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#c7c7d1"))
    c.drawString(M, H - 29.5 * mm, f"{_clip(context.get('label'), 70)} · PDB {_clip(context.get('pdb_id'), 20)} · {generated}")

    y = H - 44 * mm
    # Metric cards
    cards = [
        ("CONTACTS", str(summary.get("total") or len(contacts))),
        ("H-BONDS", str(summary.get("hbond") or 0)),
        ("MW (kDa)", f"{protparam.get('mw_kda', 0)}" if protparam.get("ok") else "--"),
        ("pI", f"{protparam.get('isoelectric_point', 0)}" if protparam.get("ok") else "--"),
        ("ENGINE", receipt["compute_engine"].replace("rust-pyo3", "Rust · PyO3").replace("python-fallback", "Python")),
    ]
    card_w = (W - 2 * M - 4 * 3 * mm) / 5
    for index, (label, value) in enumerate(cards):
        x = M + index * (card_w + 3 * mm)
        c.setFillColor(PANEL)
        c.setStrokeColor(LINE)
        c.roundRect(x, y - 16 * mm, card_w, 16 * mm, 2 * mm, fill=1, stroke=1)
        c.setFillColor(MUTED)
        c.setFont("Helvetica-Bold", 6.5)
        c.drawString(x + 3 * mm, y - 6 * mm, label)
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(x + 3 * mm, y - 12.5 * mm, _clip(value, 18))
    y -= 24 * mm

    # Summary
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(M, y, "Result summary")
    y -= 5 * mm
    summary_text = (
        f"{context.get('label')} ({context.get('pdb_id')}) was evaluated with {context.get('ligand')} using "
        f"heavy-atom contact geometry. {summary.get('total', len(contacts))} residue contacts were classified into "
        f"{summary.get('hbond', 0)} H-bonds, {summary.get('hydrophobic', 0)} hydrophobic contacts, "
        f"{summary.get('clash', 0)} clashes and {summary.get('covalent', 0)} covalent pairs. "
        f"Minimum heavy-atom distance is {summary.get('min_distance', 'n/a')} A. ProtParam computes "
        f"{protparam.get('mw_kda', '--')} kDa, pI {protparam.get('isoelectric_point', '--')}, GRAVY {protparam.get('gravy', '--')}. "
        "All values are computational hypotheses for research use."
    )
    y = _wrap(c, summary_text, M, y, W - 2 * M, 8.6, 4.6, INK)

    # Contact table
    y -= 3 * mm
    c.setFont("Helvetica-Bold", 10)
    c.drawString(M, y, "Top contact geometry")
    y -= 5 * mm
    headers = ["Residue", "Type", "Protein atom", "Ligand atom", "Distance"]
    widths = [42 * mm, 38 * mm, 38 * mm, 38 * mm, 24 * mm]
    c.setFillColor(MUTED)
    c.setFont("Helvetica-Bold", 6.5)
    x = M
    for header, width in zip(headers, widths):
        c.drawString(x, y, header.upper())
        x += width
    y -= 2 * mm
    c.setStrokeColor(LINE)
    c.line(M, y, W - M, y)
    y -= 4.2 * mm
    for row in contacts[:10]:
        c.setFillColor(INK)
        c.setFont("Helvetica", 7.4)
        values = [
            _clip(row.get("label") or f"{row.get('resname')}{row.get('resi')}", 22),
            _clip(row.get("type"), 14),
            _clip(row.get("protein_atom"), 12),
            _clip(row.get("ligand_atom"), 12),
            f"{row.get('distance', '--')} A",
        ]
        x = M
        for value, width in zip(values, widths):
            c.drawString(x, y, value)
            x += width
        y -= 3.7 * mm
        if y < 56 * mm:
            break

    # Provenance block
    y = max(y - 4 * mm, 44 * mm)
    c.setFillColor(PANEL)
    c.setStrokeColor(LINE)
    c.roundRect(M, y - 26 * mm, W - 2 * M, 26 * mm, 2 * mm, fill=1, stroke=1)
    c.setFillColor(ACCENT)
    c.setFont("Helvetica-Bold", 7)
    c.drawString(M + 4 * mm, y - 6 * mm, "PROVENANCE · VERIFY SOURCE")
    c.setFillColor(INK)
    c.setFont("Courier", 7.2)
    c.drawString(M + 4 * mm, y - 11 * mm, f"dataset   {_clip(receipt['dataset'], 74)}")
    c.drawString(M + 4 * mm, y - 15 * mm, f"sha256    {receipt['receipt']['hash']}")
    c.drawString(M + 4 * mm, y - 19 * mm, f"engine    {receipt['compute_engine']} · {receipt['compute_ms']:.3f} ms live")
    c.drawString(M + 4 * mm, y - 23 * mm, f"bytes     {receipt['receipt']['bytes']} canonical JSON · algorithm {receipt['receipt']['algorithm']}")

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 6.5)
    c.drawString(M, 12 * mm, "BioForge AI · Research and educational use only. Not medical advice. SHA-256 receipt reproducible from the canonical dataset payload.")
    c.drawRightString(W - M, 12 * mm, "Page 1 of 1")
    c.showPage()
    c.save()
    payload = path.read_bytes()
    path.unlink(missing_ok=True)
    return payload, filename
