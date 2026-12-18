"""Two-page research dossier PDF and raw scientific artifacts.

The PDF is drawn directly on a ReportLab canvas so every export is exactly
two pages regardless of payload size. CSV, SDF and PDB builders reuse the
same lab context the frontend already holds; no client-side chemistry runs.
"""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timezone
from typing import Any

from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas
from rdkit import Chem

from core.chem_utils import mol_from_smiles

PAGE_W, PAGE_H = A4
MARGIN = 38.0
CONTENT_W = PAGE_W - 2 * MARGIN

LAB_LABELS = {
    "hit-to-lead": "01 / HIT-TO-LEAD",
    "disease-triage": "02 / DISEASE TRIAGE",
    "mutation-docking": "03 / CONTACT INSPECTOR",
    "drug-safety": "04 / DRUG SAFETY",
}

MEDIA_TYPES = {
    "pdf": "application/pdf",
    "sdf": "chemical/x-mdl-sdfile",
    "pdb": "chemical/x-pdb",
    "csv": "text/csv; charset=utf-8",
}

EXTENSIONS = {"pdf": "pdf", "sdf": "sdf", "pdb": "pdb", "csv": "csv"}

INK = HexColor("#09090B")
PANEL = HexColor("#111114")
ACCENT = HexColor("#06B6D4")
ACCENT_SOFT = HexColor("#CFFAFE")
SAFE = HexColor("#10B981")
AMBER = HexColor("#F59E0B")
ALERT = HexColor("#EF4444")
TEXT = HexColor("#18181B")
MUTED = HexColor("#52525B")
FAINT = HexColor("#71717A")
HAIRLINE = HexColor("#D4D4D8")
WASH = HexColor("#F4F4F5")
WHITE = Color(1, 1, 1)


class UnsupportedFormat(ValueError):
    """Raised when a lab cannot produce the requested artifact type."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ascii(value: Any, limit: int = 4000) -> str:
    text = str(value if value is not None else "")
    replacements = {
        "\u00c5": "A",
        "\u2265": ">=",
        "\u2264": "<=",
        "\u2192": "->",
        "\u2014": "-",
        "\u2013": "-",
        "\u2026": "...",
        "\u00b7": "|",
        "\u2022": "-",
        "\u03bc": "u",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+", " ", text)
    text = text.encode("latin-1", "replace").decode("latin-1")
    return text[:limit]


def _clean(value: Any, limit: int = 120) -> str:
    return re.sub(r"\s+", " ", _ascii(value, limit)).strip()


def _num(value: Any, digits: int = 2, suffix: str = "") -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "--"
    return f"{number:.{digits}f}{suffix}"


def _int(value: Any) -> str:
    try:
        return format(int(value), ",")
    except (TypeError, ValueError):
        return "--"


def _pct(value: Any) -> str:
    try:
        return f"{float(value):.1f}%"
    except (TypeError, ValueError):
        return "--"


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _serialized_size(value: Any) -> int:
    try:
        return len(json.dumps(value, default=str).encode("utf-8"))
    except (TypeError, ValueError):
        return 0


def _guard_context(context: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(context, dict):
        raise ValueError("context must be an object")
    if _serialized_size(context) > 8_000_000:
        raise ValueError("context is too large; export a smaller selection")
    return context


def _wrap(text: str, font: str, size: float, width: float) -> list[str]:
    text = _clean(text, 2000)
    if not text:
        return [""]
    words = text.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        while pdfmetrics.stringWidth(word, font, size) > width and len(word) > 1:
            cut = len(word)
            while cut > 1 and pdfmetrics.stringWidth(word[:cut], font, size) > width:
                cut -= 1
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:cut])
            word = word[cut:]
        candidate = word if not current else current + " " + word
        if pdfmetrics.stringWidth(candidate, font, size) <= width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def _draw_wrapped(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    width: float,
    font: str = "Helvetica",
    size: float = 7.6,
    leading: float = 9.6,
    color: Color = TEXT,
    max_lines: int = 20,
) -> float:
    c.setFillColor(color)
    c.setFont(font, size)
    for line in _wrap(text, font, size, width)[:max_lines]:
        c.drawString(x, y, line)
        y -= leading
    return y


def _section(c: canvas.Canvas, y: float, label: str, note: str = "") -> float:
    c.setFillColor(ACCENT)
    c.rect(MARGIN, y - 1.5, 16, 2.2, fill=1, stroke=0)
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 8.6)
    c.drawString(MARGIN + 22, y - 1, _clean(label, 80).upper())
    if note:
        c.setFont("Helvetica", 6.8)
        c.setFillColor(FAINT)
        c.drawRightString(PAGE_W - MARGIN, y - 1, _clean(note, 80))
    return y - 15


def _draw_metrics(c: canvas.Canvas, y: float, metrics: list[tuple[str, str]]) -> float:
    rows = (len(metrics) + 3) // 4
    cell_w = CONTENT_W / 4.0
    for index, (label, value) in enumerate(metrics[:8]):
        row = index // 4
        col = index % 4
        x = MARGIN + col * cell_w
        top = y - row * 44
        c.setFillColor(WASH)
        c.setStrokeColor(HAIRLINE)
        c.setLineWidth(0.4)
        c.rect(x, top - 39, cell_w, 39, fill=1, stroke=1)
        c.setFillColor(FAINT)
        c.setFont("Helvetica-Bold", 5.8)
        c.drawString(x + 7, top - 11, _clean(label, 30).upper())
        c.setFillColor(INK)
        value_lines = _wrap(value, "Helvetica-Bold", 9.2, cell_w - 14)
        c.setFont("Helvetica-Bold", 9.2)
        c.drawString(x + 7, top - 24, value_lines[0][:44])
        if len(value_lines) > 1:
            c.setFont("Helvetica", 6.6)
            c.setFillColor(MUTED)
            c.drawString(x + 7, top - 33, value_lines[1][:54])
    return y - rows * 44 - 2


def _draw_bullets(c: canvas.Canvas, y: float, items: list[str]) -> float:
    for item in items[:5]:
        c.setFillColor(ACCENT)
        c.circle(MARGIN + 3, y + 2.3, 1.35, fill=1, stroke=0)
        y = _draw_wrapped(
            c,
            item,
            MARGIN + 11,
            y,
            CONTENT_W - 11,
            font="Helvetica",
            size=7.5,
            leading=9.4,
            color=TEXT,
            max_lines=2,
        ) - 2
    return y


def _table_row_height(
    row: list[str], widths: list[float], font: str, size: float, leading: float
) -> float:
    height = 1.0
    for value, width in zip(row, widths):
        lines = _wrap(value, font, size, max(width - 8, 12))
        height = max(height, len(lines) * leading + 5)
    return min(height, 44)


def _draw_table(
    c: canvas.Canvas,
    y: float,
    table: dict[str, Any],
    max_rows: int,
    bottom: float,
) -> tuple[float, int]:
    headers = [str(item) for item in table.get("headers") or []]
    rows = [[str(cell) for cell in row] for row in (table.get("rows") or [])]
    if not headers or not rows:
        return y, 0
    ratios = table.get("widths") or [1.0] * len(headers)
    total = sum(float(item) for item in ratios) or 1.0
    widths = [CONTENT_W * float(item) / total for item in ratios]
    size = float(table.get("size") or 7.0)
    leading = size + 2.0
    header_h = 17.0

    c.setFillColor(INK)
    c.rect(MARGIN, y - header_h, CONTENT_W, header_h, fill=1, stroke=0)
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 6.2)
    x = MARGIN
    for header, width in zip(headers, widths):
        c.drawString(x + 4, y - 11.2, _clean(header, 30).upper())
        x += width
    y -= header_h

    drawn = 0
    for index, row in enumerate(rows):
        if drawn >= max_rows:
            break
        height = _table_row_height(row, widths, "Helvetica", size, leading)
        if y - height < bottom:
            break
        if index % 2 == 0:
            c.setFillColor(HexColor("#FAFAFA"))
            c.rect(MARGIN, y - height, CONTENT_W, height, fill=1, stroke=0)
        c.setFillColor(HAIRLINE)
        c.setLineWidth(0.25)
        c.line(MARGIN, y - height, PAGE_W - MARGIN, y - height)
        c.setFillColor(TEXT)
        x = MARGIN
        for cell, width in zip(row, widths):
            lines = _wrap(cell, "Helvetica", size, max(width - 8, 12))
            line_y = y - size - 2.2
            for line in lines[:2]:
                c.setFont("Helvetica", size)
                c.drawString(x + 4, line_y, line)
                line_y -= leading
            x += width
        y -= height
        drawn += 1

    if len(rows) > drawn:
        remaining = len(rows) - drawn
        c.setFillColor(FAINT)
        c.setFont("Helvetica-Oblique", 6.4)
        c.drawString(
            MARGIN + 2,
            y - 9,
            f"{remaining} more row{'s' if remaining != 1 else ''} available in the CSV artifact.",
        )
        y -= 16
    return y, drawn


def _draw_footer(c: canvas.Canvas, page: int, dossier_id: str) -> None:
    c.setStrokeColor(HAIRLINE)
    c.setLineWidth(0.4)
    c.line(MARGIN, 30, PAGE_W - MARGIN, 30)
    c.setFillColor(FAINT)
    c.setFont("Helvetica", 6.4)
    c.drawString(MARGIN, 20, "BioForge AI | Research use only | not medical advice")
    c.setFont("Courier", 6.2)
    c.drawRightString(PAGE_W - MARGIN, 20, f"{dossier_id} | Page {page} of 2")


def _header(c: canvas.Canvas, spec: dict[str, Any], dossier_id: str, generated: str) -> None:
    c.setFillColor(INK)
    c.rect(0, PAGE_H - 112, PAGE_W, 112, fill=1, stroke=0)
    c.setFillColor(ACCENT)
    c.rect(0, PAGE_H - 112, 5, 112, fill=1, stroke=0)
    c.setFillColor(ACCENT)
    c.setFont("Helvetica-Bold", 7.4)
    c.drawString(MARGIN, PAGE_H - 34, "BIOFORGE AI")
    c.setFillColor(HexColor("#A1A1AA"))
    c.setFont("Helvetica", 6.4)
    c.drawString(MARGIN + 68, PAGE_H - 34, "RESEARCH EDITION / DOSSIER")
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(MARGIN, PAGE_H - 62, _clean(spec["title"], 62))
    c.setFillColor(HexColor("#D4D4D8"))
    c.setFont("Helvetica", 8)
    c.drawString(MARGIN, PAGE_H - 80, _clean(spec["subtitle"], 95))

    c.setFillColor(ACCENT)
    c.setFont("Helvetica-Bold", 7.2)
    c.drawRightString(PAGE_W - MARGIN, PAGE_H - 34, "2-PAGE RESEARCH DOSSIER")
    c.setFillColor(HexColor("#A1A1AA"))
    c.setFont("Courier", 6.2)
    c.drawRightString(PAGE_W - MARGIN, PAGE_H - 47, generated)
    c.drawRightString(PAGE_W - MARGIN, PAGE_H - 58, dossier_id)
    c.setFillColor(HexColor("#27272A"))
    c.rect(0, PAGE_H - 116, PAGE_W, 4, fill=1, stroke=0)


def _draw_cover_meta(c: canvas.Canvas, y: float, spec: dict[str, Any]) -> float:
    cells = spec.get("meta") or [
        ("LAB", spec["lab_label"], ""),
        ("SUBJECT", spec["subject"], ""),
        ("DATA SOURCE", spec["source"], ""),
        ("ARTIFACTS", spec["artifacts"], ""),
    ]
    cell_w = CONTENT_W / 4.0
    c.setFillColor(WASH)
    c.setStrokeColor(HAIRLINE)
    c.setLineWidth(0.35)
    c.rect(MARGIN, y - 43, CONTENT_W, 43, fill=1, stroke=1)
    for index, (label, value, detail) in enumerate(cells[:4]):
        x = MARGIN + index * cell_w
        if index:
            c.line(x, y - 43, x, y)
        c.setFillColor(FAINT)
        c.setFont("Helvetica-Bold", 5.7)
        c.drawString(x + 7, y - 13, _clean(label, 20))
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 7.4)
        c.drawString(x + 7, y - 25, _clean(value, 34))
        if detail:
            c.setFillColor(MUTED)
            c.setFont("Helvetica", 6.2)
            c.drawString(x + 7, y - 35, _clean(detail, 52))
    return y - 55


def _draw_appendix_header(c: canvas.Canvas, spec: dict[str, Any], dossier_id: str) -> None:
    c.setFillColor(INK)
    c.rect(0, PAGE_H - 54, PAGE_W, 54, fill=1, stroke=0)
    c.setFillColor(ACCENT)
    c.rect(0, PAGE_H - 54, 5, 54, fill=1, stroke=0)
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(MARGIN, PAGE_H - 25, "APPENDIX / DETAILED OBSERVATIONS")
    c.setFillColor(HexColor("#A1A1AA"))
    c.setFont("Helvetica", 7)
    c.drawString(MARGIN, PAGE_H - 39, _clean(spec["title"], 80))
    c.setFillColor(ACCENT)
    c.setFont("Courier", 6.2)
    c.drawRightString(PAGE_W - MARGIN, PAGE_H - 25, dossier_id)
    c.setFillColor(HexColor("#A1A1AA"))
    c.setFont("Helvetica", 6.4)
    c.drawRightString(PAGE_W - MARGIN, PAGE_H - 38, "Continued tables, provenance and limitations")


def _pdf(spec: dict[str, Any], dossier_id: str, generated: str) -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4, pageCompression=0)
    c.setTitle(_clean(spec["title"], 90))
    c.setAuthor("BioForge AI")
    c.setSubject("BioForge AI research dossier")
    c.setCreator("BioForge AI")
    c.setKeywords("cheminformatics, docking, pharmacovigilance, explainable ML")

    _header(c, spec, dossier_id, generated)
    y = _draw_cover_meta(c, PAGE_H - 134, spec)

    y = _section(c, y, "Executive summary")
    y = _draw_wrapped(c, spec["summary"], MARGIN, y, CONTENT_W, size=8.1, leading=10.7, max_lines=4) - 4

    y = _section(c, y, "Key metrics")
    y = _draw_metrics(c, y, spec["metrics"]) - 2

    y = _section(c, y, "Primary observations")
    y = _draw_bullets(c, y, spec["findings"]) - 6

    synthesis = spec.get("synthesis") or {}
    synthesis_text = _clean(synthesis.get("text"), 900)
    if synthesis_text:
        y = _section(
            c,
            y,
            synthesis.get("label") or "AI synthesis",
            synthesis.get("provider") or "free model",
        )
        y = _draw_wrapped(
            c, synthesis_text, MARGIN, y, CONTENT_W, size=7.6, leading=9.4, max_lines=3
        ) - 10

    table = spec["primary_table"]
    y = _section(c, y, table.get("title") or "Result table", table.get("note", ""))
    _draw_table(c, y, table, max_rows=8, bottom=58)

    _draw_footer(c, 1, dossier_id)
    c.showPage()

    _draw_appendix_header(c, spec, dossier_id)
    y = PAGE_H - 76

    for index, table in enumerate(spec.get("secondary_tables") or []):
        if index:
            y -= 10
        y = _section(c, y, table.get("title") or "Detailed table", table.get("note", ""))
        y, _ = _draw_table(c, y, table, max_rows=16 if index == 0 else 8, bottom=210)
        y -= 6

    y -= 8
    y = _section(c, y, "Methods and data provenance")
    for item in spec["methods"][:4]:
        y = _draw_wrapped(c, item, MARGIN, y, CONTENT_W, size=7.1, leading=9.0, color=MUTED, max_lines=2) - 1.5

    y = _section(c, y, "References")
    for label, url in spec["references"][:5]:
        c.setFillColor(ACCENT)
        c.setFont("Helvetica-Bold", 6.4)
        c.drawString(MARGIN, y, _clean(label, 55))
        c.setFillColor(FAINT)
        c.setFont("Courier", 5.8)
        c.drawString(MARGIN + 150, y, _clean(url, 95))
        y -= 9.2

    y -= 2
    c.setFillColor(HexColor("#FFF7ED"))
    c.setStrokeColor(HexColor("#FDBA74"))
    c.setLineWidth(0.5)
    box_top = max(y, 92)
    c.rect(MARGIN, box_top - 46, CONTENT_W, 46, fill=1, stroke=1)
    c.setFillColor(AMBER)
    c.setFont("Helvetica-Bold", 6.4)
    c.drawString(MARGIN + 7, box_top - 12, "LIMITATIONS AND COMPLIANCE")
    c.setFillColor(TEXT)
    c.setFont("Helvetica", 6.6)
    for line_index, line in enumerate(_wrap(spec["limitations"], "Helvetica", 6.6, CONTENT_W - 14)[:2]):
        c.drawString(MARGIN + 7, box_top - 23 - line_index * 8.2, line)

    _draw_footer(c, 2, dossier_id)
    c.save()
    return buffer.getvalue()


def _format_contact_type(value: Any) -> str:
    mapping = {
        "hbond": "H-bond",
        "hydrophobic": "Hydrophobic",
        "clash": "Clash",
        "covalent": "Covalent",
    }
    return mapping.get(str(value or "").lower(), _clean(value, 24) or "--")


def _reference(label: str, url: Any) -> tuple[str, str] | None:
    text = str(url or "").strip()
    if not text.startswith(("http://", "https://")):
        return None
    return _clean(label, 55), text[:300]


def _references(items: list[Any]) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            continue
        row = _reference(str(item[0]), item[1])
        if row and row[1] not in seen:
            seen.add(row[1])
            rows.append(row)
    return rows


def _spec_hit_to_lead(ctx: dict[str, Any]) -> dict[str, Any]:
    target = _clean(ctx.get("target") or "EGFR", 40)
    candidates = [row for row in _list(ctx.get("candidates")) if isinstance(row, dict)]
    selected = _dict(ctx.get("selected"))
    inspection = _dict(ctx.get("inspection"))
    if not selected and candidates:
        selected = candidates[0]
    dock = _dict(ctx.get("dock"))
    critique = _dict(ctx.get("critique"))
    chembl = _dict(ctx.get("chembl"))
    pains = _list(inspection.get("pains"))
    brenk = _list(inspection.get("brenk"))
    scores = _list(dock.get("scores"))
    best_score = scores[0] if scores else None
    selected_name = _clean(selected.get("name") or "Selected analog", 48)
    selected_smiles = _clean(selected.get("smiles") or inspection.get("smiles") or ctx.get("seed_smiles"), 160)
    top = candidates[0] if candidates else {}
    metrics = [
        ("TARGET", target),
        ("SCREENED ANALOGS", str(len(candidates))),
        ("SELECTED", selected_name),
        ("QED", _num(selected.get("qed") or inspection.get("properties", {}).get("qed"), 2)),
        ("SA SCORE", _num(inspection.get("sa_score"), 2)),
        ("BEST VINA", _num(best_score, 2, " kcal/mol")),
        ("PAINS ALERTS", str(len(pains))),
        ("BRENK ALERTS", str(len(brenk))),
    ]
    findings = []
    if top:
        findings.append(
            f"Top-ranked analog {top.get('name')} ({top.get('transform')}) reaches QED {_num(top.get('qed'), 2)} with score {_num(top.get('score'), 3)}."
        )
    findings.append(
        f"Selected {selected_name} has MW {_num(selected.get('mw'), 2)}, cLogP {_num(selected.get('logp'), 2)}, TPSA {_num(selected.get('tpsa'), 2)} A2 and {selected.get('lipinski_violations', '--')} Lipinski violations."
    )
    findings.append(
        f"Server-side RDKit flags {len(pains)} PAINS and {len(brenk)} Brenk alert(s); SA score {_num(inspection.get('sa_score'), 2)}."
    )
    if dock:
        findings.append(
            f"{dock.get('engine') or 'Docking'} returned {len(scores)} pose{'s' if len(scores) != 1 else ''}; best score {_num(best_score, 3)} kcal/mol."
        )
    if critique.get("text"):
        findings.append("Free-LLM medicinal-chemistry critique is included in the detailed observations.")
    primary = {
        "title": "Ranked analog screening table",
        "note": "Top 8 by composite score",
        "headers": ["#", "Candidate", "Edit", "QED", "SA", "Tox21", "hERG", "Score"],
        "widths": [0.5, 1.2, 1.8, 0.7, 0.6, 0.8, 0.8, 0.8],
        "rows": [
            [
                str(index + 1).zfill(2),
                row.get("name"),
                row.get("transform"),
                _num(row.get("qed"), 2),
                _num(row.get("sa_score") or (inspection.get("sa_score") if row.get("name") == selected_name else None), 1),
                _num(row.get("tox21"), 3),
                _num(row.get("herg"), 2),
                _num(row.get("score"), 3),
            ]
            for index, row in enumerate(candidates[:15])
        ],
    }
    secondary_rows = []
    if inspection:
        props = _dict(inspection.get("properties"))
        secondary_rows.extend(
            [
                ["Descriptor", "Molecular weight", _num(props.get("mw"), 2), "g/mol"],
                ["Descriptor", "cLogP", _num(props.get("logp"), 2), "logP"],
                ["Descriptor", "TPSA", _num(props.get("tpsa"), 2), "A2"],
                ["Descriptor", "HBD / HBA", f"{props.get('hbd', '--')} / {props.get('hba', '--')}", "count"],
                ["Descriptor", "QED", _num(props.get("qed"), 3), "0-1"],
                ["Descriptor", "SA score", _num(inspection.get("sa_score"), 2), "1-10"],
            ]
        )
    for alert in pains[:4]:
        secondary_rows.append(["PAINS", _clean(alert.get("name") or alert, 60), _clean(alert.get("description") or "", 80), "alert"])
    for alert in brenk[:4]:
        secondary_rows.append(["Brenk", _clean(alert.get("name") or alert, 60), _clean(alert.get("description") or "", 80), "alert"])
    if critique.get("text"):
        secondary_rows.append(["LLM critique", "Medicinal chemistry review", _clean(critique.get("text"), 120), _clean(critique.get("provider_label") or critique.get("model") or "", 30)])
    secondary = {
        "title": "Selected molecule liability profile",
        "note": selected_name,
        "headers": ["Section", "Property", "Value", "Unit"],
        "widths": [1.0, 1.5, 3.2, 0.8],
        "rows": secondary_rows or [["Descriptor", "--", "--", "--"]],
    }
    references = _references(
        [
            ("RDKit descriptors", "https://www.rdkit.org/docs/"),
            ("RCSB 2ITY EGFR", "https://www.rcsb.org/structure/2ITY"),
            ("ChEMBL target", chembl.get("url")),
        ]
    )
    return {
        "lab_label": LAB_LABELS["hit-to-lead"],
        "title": f"Hit-to-Lead Dossier / {target}",
        "subtitle": "Server-side RDKit 2D inspection, PAINS/Brenk liability flags, ADMET ranking and Vina docking",
        "subject": target,
        "source": "RDKit + ADMET models + Vina",
        "artifacts": "PDF + SDF + CSV",
        "summary": f"This dossier captures the current {target} hit-to-lead run for {selected_name}. It combines the seed structure with {len(candidates)} enumerated analog{'s' if len(candidates) != 1 else ''}, server-side structure inspection, and docking evidence. The PDF is generated from the live studio state; raw structures and the full screening table are available as SDF and CSV artifacts.",
        "meta": [
            ("LAB", LAB_LABELS["hit-to-lead"], "Module 01 / Screening"),
            ("SUBJECT", target, "Kinase hit-to-lead"),
            ("DATA SOURCE", "RDKit + ADMET + Vina", "Server-side engines"),
            ("ARTIFACTS", "PDF + SDF + CSV", "2-page report"),
        ],
        "metrics": metrics,
        "findings": findings,
        "synthesis": (
            {
                "text": critique.get("text"),
                "provider": critique.get("provider_label") or critique.get("model"),
                "label": "AI synthesis",
            }
            if critique.get("text")
            else {
                "text": (
                    f"The composite ranking favors {top.get('name')} ({top.get('transform')}) at score "
                    f"{_num(top.get('score'), 3)}. The selected {selected_name} keeps QED "
                    f"{_num(selected.get('qed'), 2)} with {len(pains)} PAINS and {len(brenk)} Brenk "
                    f"alert(s); Vina scores the top pose at {_num(best_score, 2)} kcal/mol. Treat the "
                    "ADMET probabilities and docking score as prioritization signals, not measurements."
                ),
                "provider": "BioForge scoring engine",
                "label": "Analytical synthesis",
            }
        ),
        "primary_table": primary,
        "secondary_tables": [
            {
                "title": "Complete analog screening table",
                "note": "All enumerated analogs",
                "headers": ["#", "Candidate", "Edit", "MW", "cLogP", "QED", "SA", "Tox21", "Score"],
                "widths": [0.45, 1.0, 1.7, 0.75, 0.7, 0.6, 0.55, 0.7, 0.7],
                "rows": [
                    [
                        str(index + 1).zfill(2),
                        row.get("name"),
                        row.get("transform"),
                        _num(row.get("mw"), 1),
                        _num(row.get("logp"), 2),
                        _num(row.get("qed"), 2),
                        _num(row.get("sa_score"), 1),
                        _num(row.get("tox21"), 3),
                        _num(row.get("score"), 3),
                    ]
                    for index, row in enumerate(candidates[:15])
                ],
            },
            secondary,
        ],
        "methods": [
            "RDKit 2023.09 computes canonical SMILES, descriptors, QED, SA score and FilterCatalog PAINS/Brenk alerts server-side.",
            "ADMET probabilities are supplied by the pinned local TDC/ML models; Vina docking uses the cached 2ITY ATP-pocket box.",
            "Composite scores rank QED, predicted Tox21/hERG liability and synthetic accessibility; no client-side chemistry runs.",
        ],
        "references": references,
        "limitations": "Computational research demo. Predicted ADMET and docking scores are not experimental measurements and must not be used for clinical decisions.",
    }


FEATURE_LABELS = {
    "age": "Age",
    "systolic_bp": "Systolic BP",
    "cholesterol": "Total cholesterol",
    "glucose": "Fasting glucose",
    "bmi": "Body mass index",
    "max_hr": "Max heart rate",
}


def _feature_label(key: Any) -> str:
    text = str(key or "")
    return FEATURE_LABELS.get(text, text.replace("_", " ").title())


def _spec_disease_triage(ctx: dict[str, Any]) -> dict[str, Any]:
    prediction = _dict(ctx.get("prediction"))
    features = _dict(prediction.get("features") or ctx.get("features"))
    drivers = [row for row in _list(prediction.get("drivers")) if isinstance(row, dict)]
    tier = _dict(prediction.get("tier"))
    evidence = [row for row in _list(ctx.get("evidence")) if isinstance(row, dict)]
    model_key = _clean(ctx.get("model_key") or prediction.get("model_key") or "cardiovascular", 30)
    label = _clean(prediction.get("model_label") or model_key, 48)
    top = drivers[0] if drivers else {}
    metrics = [
        ("MODEL", label),
        ("RISK", _pct(prediction.get("risk_pct"))),
        ("TIER", _clean(tier.get("label") or "--", 24)),
        ("TOP DRIVER", _clean(top.get("label") or "--", 30)),
        ("SHAP", _num(top.get("shap"), 3)),
        ("BASE VALUE", _num(prediction.get("base_value"), 3)),
        ("FEATURES", str(len(features))),
        ("EVIDENCE", str(len(evidence))),
    ]
    findings = []
    if drivers:
        findings.append(
            f"The calibrated model estimates {_pct(prediction.get('risk_pct'))} risk ({tier.get('label') or 'tier n/a'}); the largest contribution is {top.get('label')} with SHAP {_num(top.get('shap'), 3)}."
        )
    for driver in drivers[1:4]:
        findings.append(
            f"{driver.get('label')} = {_num(driver.get('value'), 2)} {driver.get('unit') or ''} shifts risk {driver.get('direction') or 'up'} (SHAP {_num(driver.get('shap'), 3)}, |SHAP| {_num(driver.get('abs_shap'), 3)})."
        )
    if evidence:
        findings.append(
            f"{len(evidence)} driver{'s' if len(evidence) != 1 else ''} "
            f"{'are' if len(evidence) != 1 else 'is'} grounded in PubMed abstracts; citations are listed on page 2."
        )
    primary = {
        "title": "Exact SHAP driver table",
        "note": "Top 8 features",
        "headers": ["Feature", "Value", "SHAP", "Direction", "Normal range"],
        "widths": [1.8, 0.9, 0.8, 1.0, 1.8],
        "rows": [
            [
                row.get("label") or row.get("feature"),
                _num(row.get("value"), 2, " " + str(row.get("unit") or "")),
                _num(row.get("shap"), 3),
                _clean(row.get("direction"), 30),
                _clean(row.get("normal"), 40),
            ]
            for row in drivers[:12]
        ],
    }
    evidence_rows = []
    for item in evidence[:8]:
        driver = _dict(item.get("driver"))
        papers = _list(_dict(item.get("papers")).get("papers"))
        for paper in papers[:1]:
            if not isinstance(paper, dict):
                continue
            evidence_rows.append(
                [
                    driver.get("label") or driver.get("feature"),
                    _clean(paper.get("journal"), 32),
                    str(paper.get("year") or "--"),
                    f"PMID {paper.get('pmid')}" if paper.get("pmid") else "--",
                    _clean(paper.get("title"), 110),
                ]
            )
    secondary = {
        "title": "PubMed evidence map",
        "note": "Driver-grounded abstracts",
        "headers": ["Driver", "Journal", "Year", "PMID", "Title"],
        "widths": [1.1, 1.0, 0.5, 0.8, 3.0],
        "rows": evidence_rows or [["--", "--", "--", "--", "No PubMed records were attached to this run."]],
    }
    references = []
    for item in evidence[:8]:
        for paper in _list(_dict(item.get("papers")).get("papers"))[:2]:
            if isinstance(paper, dict):
                references.append((f"PubMed {paper.get('pmid')}", paper.get("url")))
    references = _references(references + [("PubMed E-utilities", "https://pubmed.ncbi.nlm.nih.gov/")])
    return {
        "lab_label": LAB_LABELS["disease-triage"],
        "title": f"Disease Triage Dossier / {label}",
        "subtitle": "Calibrated cardiometabolic risk, exact SHAP attribution and PubMed-grounded evidence",
        "subject": label,
        "source": "Local calibrated ML + PubMed",
        "artifacts": "PDF + CSV",
        "summary": f"This dossier records the current {label} triage run. The selected features produce a calibrated risk of {_pct(prediction.get('risk_pct'))} ({tier.get('label') or 'tier n/a'}). Exact SHAP values explain the contribution of every input, and PubMed abstracts ground the top drivers. The full feature/driver table is available in the CSV artifact.",
        "meta": [
            ("LAB", LAB_LABELS["disease-triage"], "Module 02 / Explainability"),
            ("SUBJECT", label, _clean(ctx.get("model_key"), 30)),
            ("DATA SOURCE", "Calibrated ML + PubMed", "Local models"),
            ("ARTIFACTS", "PDF + CSV", "2-page report"),
        ],
        "metrics": metrics,
        "findings": findings,
        "synthesis": (
            {
                "text": _dict(ctx.get("summary")).get("text"),
                "provider": _dict(ctx.get("summary")).get("provider_label"),
                "label": "AI synthesis",
            }
            if _dict(ctx.get("summary")).get("text")
            else {
                "text": (
                    f"The calibrated {label} model returns {_pct(prediction.get('risk_pct'))} risk "
                    f"({tier.get('label') or 'tier n/a'}). {top.get('label') or 'The leading feature'} "
                    f"is the largest contributor with SHAP {_num(top.get('shap'), 3)}, and "
                    f"{len(evidence)} driver(s) carry PubMed evidence. This is a model estimate, not a "
                    "diagnosis."
                ),
                "provider": "BioForge SHAP engine",
                "label": "Analytical synthesis",
            }
        ),
        "primary_table": primary,
        "secondary_tables": [
            secondary,
            {
                "title": "Input feature snapshot",
                "note": "Current studio values",
                "headers": ["Feature", "Value", "Feature", "Value"],
                "widths": [1.4, 1.1, 1.4, 1.1],
                "rows": [
                    [
                        _feature_label(list(features.keys())[index]) if index < len(features) else "",
                        _num(list(features.values())[index], 2) if index < len(features) else "",
                        _feature_label(list(features.keys())[index + 6]) if index + 6 < len(features) else "",
                        _num(list(features.values())[index + 6], 2) if index + 6 < len(features) else "",
                    ]
                    for index in range(6)
                ],
            },
        ],
        "methods": [
            "The local calibrated classifier returns a probability and tier; exact SHAP values decompose the margin into feature contributions.",
            "PubMed E-utilities retrieve abstracts for the top drivers; the free-LLM synthesis is restricted to those citations.",
            "Feature values are normalized with the model's pinned preprocessing metadata before scoring.",
        ],
        "references": references,
        "limitations": "Research and educational demo only. Risk estimates are model outputs, not a diagnosis or treatment recommendation.",
    }


def _spec_mutation_docking(ctx: dict[str, Any]) -> dict[str, Any]:
    contacts = [row for row in _list(ctx.get("contacts")) if isinstance(row, dict)]
    summary = _dict(ctx.get("summary"))
    thresholds = _dict(ctx.get("thresholds"))
    label = _clean(ctx.get("label") or "Contact preset", 60)
    pdb_id = _clean(ctx.get("pdb_id"), 12)
    ligand = _clean(ctx.get("ligand"), 80)
    protein = _clean(ctx.get("protein"), 40)
    mutation = _clean(ctx.get("mutation"), 40)
    wild_type = mutation in {"", "-", "WT", "None", "wild type", "Wild type"}
    if wild_type:
        mutation = "WT"
    method = _clean(ctx.get("method"), 90)
    metrics = [
        ("TARGET", label),
        ("PDB", pdb_id),
        ("LIGAND", ligand),
        ("CONTACTS", str(summary.get("total") or len(contacts))),
        ("H-BONDS", str(summary.get("hbond") or 0)),
        ("HYDROPHOBIC", str(summary.get("hydrophobic") or 0)),
        ("CLASH / COVALENT", f"{summary.get('clash') or 0} / {summary.get('covalent') or 0}"),
        ("MIN DISTANCE", _num(summary.get("min_distance"), 2, " A")),
    ]
    findings = []
    if summary:
        findings.append(
            f"{label} ({pdb_id}) has {summary.get('total')} residue contacts across {summary.get('residues')} residues: {summary.get('hbond')} H-bonds, {summary.get('hydrophobic')} hydrophobic and {summary.get('clash')} clashes."
        )
        findings.append(
            f"Closest contact is {summary.get('top_contact_detail') or summary.get('top_contact') or 'n/a'} with a minimum distance of {_num(summary.get('min_distance'), 2)} A."
        )
    covalent = [row for row in contacts if row.get("type") == "covalent"]
    if covalent:
        findings.append(
            f"{len(covalent)} covalent contact{'s' if len(covalent) != 1 else ''} detected, "
            f"including {covalent[0].get('label')} at {_num(covalent[0].get('distance'), 2)} A."
        )
    findings.append(
        f"Contact thresholds: H-bond <= {_num(thresholds.get('hbond'), 1)} A, hydrophobic <= {_num(thresholds.get('hydrophobic'), 1)} A, clash < {_num(thresholds.get('clash'), 1)} A."
    )
    findings.append(f"Method: {method or 'cached RCSB coordinates with heavy-atom distance analysis'}.")
    primary = {
        "title": "Top atomic contacts",
        "note": "Closest contact per residue",
        "headers": ["Residue", "Type", "Protein atom", "Ligand atom", "Distance (A)", "Chain"],
        "widths": [1.0, 0.9, 1.0, 1.0, 0.8, 0.5],
        "rows": [
            [
                row.get("label") or f"{row.get('resname')} {row.get('resi')}",
                _format_contact_type(row.get("type")),
                row.get("protein_atom"),
                row.get("ligand_atom"),
                _num(row.get("distance"), 2),
                row.get("chain"),
            ]
            for row in contacts[:16]
        ],
    }
    secondary = {
        "title": "Full contact geometry",
        "note": "All cached contacts",
        "headers": ["#", "Residue", "Type", "P atom", "L atom", "Distance", "Chain"],
        "widths": [0.4, 1.2, 0.9, 0.9, 0.9, 0.8, 0.5],
        "rows": [
            [
                str(index + 1).zfill(2),
                row.get("label") or f"{row.get('resname')} {row.get('resi')}",
                _format_contact_type(row.get("type")),
                row.get("protein_atom"),
                row.get("ligand_atom"),
                _num(row.get("distance"), 2),
                row.get("chain"),
            ]
            for index, row in enumerate(contacts[:16])
        ],
    }
    notes = _clean(ctx.get("notes"), 220)
    protparam = _dict(ctx.get("protparam"))
    protparam_ok = bool(protparam.get("ok"))

    from core import rust_bridge

    receipt_payload = {
        "label": label,
        "pdb_id": pdb_id,
        "ligand": ligand,
        "protein": protein,
        "mutation": mutation,
        "contacts": contacts,
        "summary": summary,
        "thresholds": thresholds,
        "protparam": protparam,
    }
    native_receipt = rust_bridge.receipt(receipt_payload, dataset=f"RCSB:{pdb_id}:{label}")
    diff = None
    wt_rows = [row for row in _list(ctx.get("wt_contacts")) if isinstance(row, dict)]
    mut_rows = [row for row in _list(ctx.get("mutant_contacts")) if isinstance(row, dict)]
    if wt_rows and mut_rows:
        diff = rust_bridge.dossier_diff(
            {"contacts": wt_rows},
            {"contacts": mut_rows},
            {"target": label, "pdb_id": pdb_id, "mutation": mutation},
        )
    receipt_hash = native_receipt["receipt"]["hash"]
    provenance_rows = [
        ["Dataset", f"RCSB:{pdb_id}:{label}", "SHA-256", receipt_hash],
        ["Algorithm", native_receipt["receipt"]["algorithm"], "Bytes", str(native_receipt["receipt"]["bytes"])],
        ["Engine", native_receipt["compute_engine"], "Compute", f"{native_receipt['compute_ms']:.3f} ms"],
        ["Contacts", str(len(contacts)), "Verification", "recompute payload hash"],
    ]
    provenance_table = {
        "title": "Provenance · SHA-256 receipt",
        "note": "bioforge_accel dossier_stats",
        "headers": ["Field", "Value", "Field", "Value"],
        "widths": [0.9, 2.1, 0.9, 1.3],
        "rows": provenance_rows,
    }
    diff_table = None
    if diff:
        delta = diff["delta"]
        diff_table = {
            "title": "WT → mutant contact diff",
            "note": "dossier_stats",
            "headers": ["Metric", "Value", "Metric", "Value"],
            "widths": [1.1, 1.0, 1.1, 1.0],
            "rows": [
                ["Lost contacts", str(delta["lost_contacts"]), "Gained contacts", str(delta["gained_contacts"])],
                ["Lost H-bonds", str(delta["lost_hbonds"]), "Gained clashes", str(delta["gained_clashes"])],
                ["Common contacts", str(delta["common_contacts"]), "Mean shift", _num(delta["mean_distance_shift"], 2, " A")],
                ["Rust engine", diff["compute_engine"], "Compute", f"{diff['compute_ms']:.3f} ms"],
            ],
        }
    references = _references(
        [
            (f"RCSB {pdb_id}", ctx.get("source") or f"https://www.rcsb.org/structure/{pdb_id}"),
            ("Protein Data Bank", "https://www.rcsb.org/"),
        ]
    )
    return {
        "lab_label": LAB_LABELS["mutation-docking"],
        "title": f"Contact Inspector Dossier / {label}",
        "subtitle": "Protein-ligand hydrogen bonds, hydrophobic contacts, steric clashes and covalent geometry",
        "subject": f"{protein} (WT)" if wild_type else f"{protein} {mutation}".strip(),
        "source": "RCSB PDB + BioPython/RDKit",
        "artifacts": "PDF + PDB + SDF + CSV",
        "summary": f"This dossier captures the {label} contact geometry for {ligand} in PDB {pdb_id}. One closest contact per residue is classified by heavy-atom distance, with H-bonds at or below 3.5 A, hydrophobic contacts at or below 4.0 A, and steric clashes below 2.5 A. {notes}",
        "meta": [
            ("LAB", LAB_LABELS["mutation-docking"], "Module 03 / Contact geometry"),
            ("SUBJECT", f"{protein} (WT)" if wild_type else f"{protein} {mutation}".strip(), f"PDB {pdb_id}"),
            ("DATA SOURCE", "RCSB PDB + BioPython", method[:32]),
            ("ARTIFACTS", "PDF + PDB + SDF + CSV", "2-page report"),
        ],
        "metrics": metrics,
        "findings": findings,
        "synthesis": {
            "text": (
                f"{label} buries {ligand} against {protein} with {summary.get('total')} classified "
                f"contacts. The closest contact is {summary.get('top_contact_detail') or summary.get('top_contact') or 'n/a'} "
                f"at {_num(summary.get('min_distance'), 2)} A. H-bond and hydrophobic contacts dominate "
                "the interface; the aligned complex PDB and ligand SDF are exported for PyMOL or "
                "ChimeraX review."
            ),
            "provider": "BioForge contact analyzer",
            "label": "Structural interpretation",
        },
        "primary_table": primary,
        "secondary_tables": [
            secondary,
            provenance_table,
            *([diff_table] if diff_table else []),
            {
                "title": "Developability · ProtParam",
                "note": "BioPython ProteinAnalysis",
                "headers": ["Metric", "Value", "Metric", "Value"],
                "widths": [1.1, 1.0, 1.1, 1.0],
                "rows": [
                    ["MW (kDa)", _num(protparam.get("mw_kda"), 2) if protparam_ok else "--", "pI", _num(protparam.get("isoelectric_point"), 2) if protparam_ok else "--"],
                    ["GRAVY", _num(protparam.get("gravy"), 3) if protparam_ok else "--", "Instability", _num(protparam.get("instability_index"), 1) if protparam_ok else "--"],
                    ["Stable", ("yes" if protparam.get("is_stable") else "no") if protparam_ok else "--", "Aromaticity", _num(protparam.get("aromaticity"), 3) if protparam_ok else "--"],
                    ["Helix", _pct(protparam.get("helix_frac")) if protparam_ok else "--", "Sheet", _pct(protparam.get("sheet_frac")) if protparam_ok else "--"],
                ],
            },
            {
                "title": "Preset metadata",
                "note": pdb_id,
                "headers": ["Field", "Value", "Field", "Value"],
                "widths": [1.0, 1.9, 1.0, 1.5],
                "rows": [
                    ["Target", label, "PDB", pdb_id],
                    ["Protein", protein, "Mutation", mutation],
                    ["Ligand", ligand, "Chain", _clean(ctx.get("chain") or "--", 12)],
                    ["Method", method, "Residues", str(summary.get("residues") or "--")],
                    ["H-bond cutoff", _num(thresholds.get("hbond"), 1, " A"), "Hydrophobic cutoff", _num(thresholds.get("hydrophobic"), 1, " A")],
                    ["Clash cutoff", _num(thresholds.get("clash"), 1, " A"), "Top contact", _clean(summary.get("top_contact"), 30)],
                ],
            },
        ],
        "methods": [
            "Contacts are computed from heavy-atom coordinates with BioPython/RDKit; the closest interaction per residue is retained.",
            "Hydrogen bonds are donor-acceptor N/O pairs <= 3.5 A; hydrophobic contacts are C-C pairs <= 4.0 A; clashes are < 2.5 A.",
            "Covalent C-S contacts <= 2.05 A are classified as covalent rather than steric clashes. BRAF WT uses a docked Vemurafenib pose in 4MNE chain B.",
            "Developability metrics are computed with BioPython ProtParam; instability index < 40 is predicted stable in vitro.",
        ],
        "provenance": native_receipt,
        "contact_diff": diff,
        "references": references,
        "limitations": "Cached coordinates and geometric rules are approximations. Contact classification does not replace a curated structural or biochemical assay.",
    }


def _spec_drug_safety(ctx: dict[str, Any]) -> dict[str, Any]:
    drugs = [_clean(item, 40) for item in _list(ctx.get("drugs")) if _clean(item, 40)]
    faers = _dict(ctx.get("faers"))
    interactions = _dict(ctx.get("interactions"))
    summary = _dict(interactions.get("summary"))
    events = [row for row in _list(faers.get("top_events")) if isinstance(row, dict)]
    conflicts = [row for row in _list(interactions.get("conflicts")) if isinstance(row, dict)]
    pgx = [row for row in _list(interactions.get("pgx_alerts")) if isinstance(row, dict)]
    serious = _dict(faers.get("serious"))
    brief = _dict(ctx.get("brief"))
    metrics = [
        ("REGIMEN", " + ".join(drugs[:3]) if drugs else "--"),
        ("INDEX DRUG", drugs[0] if drugs else "--"),
        ("FAERS REPORTS", _int(faers.get("total_reports"))),
        ("SERIOUS", _pct(serious.get("serious_pct"))),
        ("RISK LEVEL", _clean(summary.get("risk_level") or faers.get("risk_tier") or "--", 24)),
        ("DDI CONFLICTS", str(summary.get("conflict_count") if summary else len(conflicts))),
        ("PGX ALERTS", str(summary.get("pgx_count") if summary else len(pgx))),
        ("TOP PRR", _num(faers.get("top_prr"), 2)),
    ]
    findings = []
    if faers:
        findings.append(
            f"{faers.get('drug') or (drugs[0] if drugs else 'Index drug')} has {_int(faers.get('total_reports'))} FAERS reports with {_pct(serious.get('serious_pct'))} serious outcomes."
        )
        findings.append(
            f"Strongest disproportionality signal: {faers.get('top_prr_event') or 'n/a'} (PRR {_num(faers.get('top_prr'), 2)})."
        )
    if conflicts:
        top = conflicts[0]
        findings.append(
            f"{len(conflicts)} CYP450 conflict{'s' if len(conflicts) != 1 else ''}; highest severity "
            f"{top.get('severity')} for {top.get('victim')} + {top.get('perpetrator')} via {top.get('enzyme')}."
        )
    else:
        findings.append("No curated CYP450 conflict was detected in the current regimen.")
    if pgx:
        findings.append(
            f"{len(pgx)} CPIC pharmacogenomic alert{'s' if len(pgx) != 1 else ''}, including "
            f"{pgx[0].get('gene')} / {pgx[0].get('drug')} ({pgx[0].get('cpic_level') or 'level n/a'})."
        )
    if brief.get("text"):
        findings.append("A cited free-LLM safety brief is included in the appendix.")
    primary = {
        "title": "OpenFDA FAERS disproportionality",
        "note": "Top reported reactions",
        "headers": ["Reaction (MedDRA)", "Reports", "Share", "PRR", "Signal"],
        "widths": [2.4, 0.8, 0.7, 0.7, 0.6],
        "rows": [
            [
                row.get("term"),
                _int(row.get("count")),
                _pct(row.get("pct")),
                _num(row.get("prr"), 2),
                "YES" if row.get("signal") else "no",
            ]
            for row in events[:10]
        ],
    }
    conflict_rows = [
        [
            row.get("severity"),
            row.get("enzyme"),
            f"{row.get('victim')} + {row.get('perpetrator')}",
            _clean(row.get("effect"), 80),
            _clean(row.get("recommendation"), 100),
        ]
        for row in conflicts[:8]
    ]
    pgx_rows = [
        [
            row.get("gene"),
            row.get("drug"),
            _clean(row.get("phenotype"), 40),
            _clean(row.get("cpic_level") or row.get("risk"), 30),
            _clean(row.get("recommendation"), 100),
        ]
        for row in pgx[:6]
    ]
    matrix_rows = []
    for row in _list(interactions.get("matrix"))[:8]:
        if not isinstance(row, dict):
            continue
        roles = []
        for cell in _list(row.get("cells")):
            if isinstance(cell, dict) and cell.get("severity") not in (None, "none"):
                roles.append(f"{cell.get('enzyme')}:{cell.get('short') or cell.get('severity')}")
        matrix_rows.append([
            row.get("drug"),
            "yes" if row.get("known") else "no",
            _clean(row.get("drug_class"), 30),
            _num(row.get("mw"), 1),
            ", ".join(roles)[:80] or "no major role",
        ])
    secondary_tables = [
        {
            "title": "CYP450 polypharmacy conflicts",
            "note": "Curated knowledge base",
            "headers": ["Severity", "Enzyme", "Pair", "Effect", "Action"],
            "widths": [0.7, 0.6, 1.4, 1.6, 2.0],
            "rows": conflict_rows or [["--", "--", "--", "No conflicts detected.", "--"]],
        },
        {
            "title": "CPIC pharmacogenomic alerts",
            "note": "Gene-drug guidance",
            "headers": ["Gene", "Drug", "Phenotype", "Level", "Recommendation"],
            "widths": [0.7, 1.0, 1.1, 0.6, 2.2],
            "rows": pgx_rows or [["--", "--", "--", "--", "No PGx alert for this regimen."]],
        },
        {
            "title": "Regimen CYP450 coverage",
            "note": "Curated matrix",
            "headers": ["Drug", "Known", "Class", "MW", "Major roles"],
            "widths": [1.1, 0.5, 1.2, 0.6, 2.4],
            "rows": matrix_rows or [["--", "--", "--", "--", "No matrix rows returned."]],
        },
    ]
    references = _references(
        [
            ("openFDA FAERS", "https://open.fda.gov/apis/drug/event/"),
            ("CPIC guidelines", "https://cpicpgx.org/guidelines/"),
            ("PharmGKB", "https://www.pharmgkb.org/"),
        ]
    )
    return {
        "lab_label": LAB_LABELS["drug-safety"],
        "title": "Drug Safety Dossier / FAERS + PGx",
        "subtitle": "OpenFDA pharmacovigilance, CYP450 cross-inhibition and CPIC pharmacogenomic guidance",
        "subject": drugs[0] if drugs else "Polypharmacy",
        "source": "openFDA + curated CYP450/CPIC",
        "artifacts": "PDF + CSV",
        "summary": f"This dossier summarizes the current {len(drugs)}-drug regimen. It combines live FAERS disproportionality for the index drug with a curated CYP450 interaction matrix and CPIC gene-drug alerts. The regimen risk level is {summary.get('risk_level') or faers.get('risk_tier') or 'not available'}; the CSV artifact contains the full event and interaction tables.",
        "meta": [
            ("LAB", LAB_LABELS["drug-safety"], "Module 04 / Pharmacovigilance"),
            ("SUBJECT", drugs[0] if drugs else "Polypharmacy", f"{len(drugs)} drugs"),
            ("DATA SOURCE", "openFDA + CPIC", "24 h disk cache"),
            ("ARTIFACTS", "PDF + CSV", "2-page report"),
        ],
        "metrics": metrics,
        "findings": findings,
        "synthesis": (
            {
                "text": brief.get("text"),
                "provider": brief.get("provider_label"),
                "label": "AI synthesis",
            }
            if brief.get("text")
            else {
                "text": (
                    f"The {len(drugs)}-drug regimen carries {summary.get('risk_level') or 'unknown'} "
                    f"curated risk with {len(conflicts)} CYP450 conflict(s) and {len(pgx)} CPIC "
                    f"alert(s). FAERS lists {_int(faers.get('total_reports'))} reports for the index "
                    f"drug with a top PRR of {_num(faers.get('top_prr'), 2)}. Spontaneous reports do "
                    "not establish causation; verify against the full interaction table."
                ),
                "provider": "BioForge pharmacovigilance engine",
                "label": "Analytical synthesis",
            }
        ),
        "primary_table": primary,
        "secondary_tables": secondary_tables,
        "methods": [
            "OpenFDA drug/event reports are cached for 24 hours on disk with a SHA-1 key; PRR is computed from observed and expected counts.",
            "The curated knowledge base encodes CYP450 substrates, inhibitors and inducers plus CPIC gene-drug recommendations.",
            "The optional LLM brief is restricted to the supplied FAERS, CYP450 and PGx observations and must cite them.",
        ],
        "references": references,
        "limitations": "FAERS reports are spontaneous and unverified; PRR does not establish causation. Curated DDI/PGx guidance is for research demonstration, not prescribing.",
    }


SPEC_BUILDERS = {
    "hit-to-lead": _spec_hit_to_lead,
    "disease-triage": _spec_disease_triage,
    "mutation-docking": _spec_mutation_docking,
    "drug-safety": _spec_drug_safety,
}


def _build_spec(lab: str, context: dict[str, Any]) -> dict[str, Any]:
    builder = SPEC_BUILDERS.get(lab)
    if builder is None:
        raise UnsupportedFormat(f"unknown lab '{lab}'")
    return builder(context)


def filename(lab: str, fmt: str, when: datetime | None = None) -> str:
    stamp = (when or _now()).strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-z0-9-]+", "-", lab.lower()).strip("-") or "lab"
    return f"bioforge-{slug}-{stamp}.{EXTENSIONS.get(fmt, fmt)}"


def build(
    lab: str,
    fmt: str,
    context: dict[str, Any],
    title: str | None = None,
) -> tuple[bytes, str, str]:
    """Return (payload, media_type, filename) for a dossier request."""
    if fmt not in MEDIA_TYPES:
        raise UnsupportedFormat(f"unknown format '{fmt}'")
    context = _guard_context(context)
    now = _now()
    name = filename(lab, fmt, now)
    if fmt == "pdf":
        spec = _build_spec(lab, context)
        if title:
            spec["title"] = _clean(title, 90)
        dossier_id = f"BF-{now.strftime('%Y%m%d-%H%M%S')}-{lab[:3].upper()}"
        generated = now.strftime("%d %b %Y %H:%M UTC")
        return _pdf(spec, dossier_id, generated), MEDIA_TYPES[fmt], name
    if fmt == "csv":
        return _csv(lab, context), MEDIA_TYPES[fmt], name
    if fmt == "sdf":
        return _sdf(lab, context), MEDIA_TYPES[fmt], name
    if fmt == "pdb":
        return _pdb(lab, context), MEDIA_TYPES[fmt], name
    raise UnsupportedFormat(f"unsupported format '{fmt}'")


def _csv_bytes(rows: list[list[Any]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    for row in rows:
        writer.writerow([_csv_cell(value) for value in row])
    return buffer.getvalue().encode("utf-8")


def _csv_cell(value: Any) -> str:
    text = _clean(value, 500)
    if text.startswith(("=", "+", "-", "@")):
        text = "'" + text
    return text


def _csv(lab: str, ctx: dict[str, Any]) -> bytes:
    if lab == "hit-to-lead":
        candidates = [row for row in _list(ctx.get("candidates")) if isinstance(row, dict)]
        rows = [[
            "rank", "name", "transform", "smiles", "formula", "mw", "logp", "hbd", "hba",
            "tpsa", "rotb", "rings", "qed", "sa_score", "pains", "brenk", "tox21", "herg", "score",
        ]]
        for index, row in enumerate(candidates, start=1):
            rows.append([
                index, row.get("name"), row.get("transform"), row.get("smiles"), row.get("formula"),
                row.get("mw"), row.get("logp"), row.get("hbd"), row.get("hba"), row.get("tpsa"),
                row.get("rotb"), row.get("rings"), row.get("qed"), row.get("sa_score"),
                row.get("pains_count"), row.get("brenk_count"), row.get("tox21"), row.get("herg"),
                row.get("score"),
            ])
        if len(rows) == 1:
            selected = _dict(ctx.get("selected"))
            rows.append([1, selected.get("name"), selected.get("transform"), selected.get("smiles")])
        return _csv_bytes(rows)

    if lab == "disease-triage":
        prediction = _dict(ctx.get("prediction"))
        drivers = [row for row in _list(prediction.get("drivers")) if isinstance(row, dict)]
        features = _dict(prediction.get("features") or ctx.get("features"))
        rows = [["section", "key", "label", "value", "unit", "shap", "direction", "detail"]]
        for key, value in features.items():
            rows.append(["feature", key, _feature_label(key), value, "", "", "", ""])
        for row in drivers:
            rows.append([
                "driver", row.get("feature"), row.get("label"), row.get("value"), row.get("unit"),
                row.get("shap"), row.get("direction"), row.get("normal"),
            ])
        rows.append([
            "prediction", "risk", prediction.get("model_label"), prediction.get("risk_pct"),
            "percent", "", "", _dict(prediction.get("tier")).get("label"),
        ])
        for item in _list(ctx.get("evidence")):
            item = _dict(item)
            driver = _dict(item.get("driver"))
            for paper in _list(_dict(item.get("papers")).get("papers"))[:2]:
                if isinstance(paper, dict):
                    rows.append([
                        "evidence", paper.get("pmid"), driver.get("label"), paper.get("year"),
                        "", "", "", paper.get("title"),
                    ])
        return _csv_bytes(rows)

    if lab == "mutation-docking":
        contacts = [row for row in _list(ctx.get("contacts")) if isinstance(row, dict)]
        rows = [[
            "id", "residue", "resname", "resi", "chain", "type", "protein_atom", "ligand_atom",
            "distance_a", "protein_x", "protein_y", "protein_z", "ligand_x", "ligand_y", "ligand_z",
        ]]
        for row in contacts:
            p = _list(row.get("protein_xyz")) + ["", "", ""]
            l = _list(row.get("ligand_xyz")) + ["", "", ""]
            rows.append([
                row.get("id"), row.get("label"), row.get("resname"), row.get("resi"), row.get("chain"),
                _format_contact_type(row.get("type")), row.get("protein_atom"), row.get("ligand_atom"),
                row.get("distance"), p[0], p[1], p[2], l[0], l[1], l[2],
            ])
        return _csv_bytes(rows)

    if lab == "drug-safety":
        faers = _dict(ctx.get("faers"))
        interactions = _dict(ctx.get("interactions"))
        rows = [["section", "item", "detail", "value", "count", "prr", "signal"]]
        rows.append(["FAERS", "total_reports", faers.get("drug"), faers.get("total_reports"), "", "", ""])
        rows.append(["FAERS", "serious_pct", faers.get("drug"), _dict(faers.get("serious")).get("serious_pct"), "", "", ""])
        for event in _list(faers.get("top_events")):
            if isinstance(event, dict):
                rows.append([
                    "FAERS_EVENT", event.get("term"), faers.get("drug"), event.get("pct"),
                    event.get("count"), event.get("prr"), "yes" if event.get("signal") else "no",
                ])
        for conflict in _list(interactions.get("conflicts")):
            if isinstance(conflict, dict):
                rows.append([
                    "CYP450_CONFLICT", conflict.get("enzyme"),
                    f"{conflict.get('victim')} + {conflict.get('perpetrator')}",
                    conflict.get("severity"), "", "", conflict.get("recommendation"),
                ])
        for alert in _list(interactions.get("pgx_alerts")):
            if isinstance(alert, dict):
                rows.append([
                    "PGX_ALERT", alert.get("gene"), alert.get("drug"), alert.get("cpic_level"),
                    "", "", alert.get("recommendation"),
                ])
        return _csv_bytes(rows)

    raise UnsupportedFormat(f"CSV is not available for '{lab}'")


def _sdf_text(ctx: dict[str, Any]) -> str | None:
    dock = _dict(ctx.get("dock"))
    raw = dock.get("sdf") or dock.get("poses_sdf") or dock.get("top_pose_sdf")
    if not raw:
        raw = ctx.get("ligand_sdf") or ctx.get("poses_sdf")
    if isinstance(raw, str) and raw.strip():
        clean = _ascii(raw, 1_500_000)
        if "$$$$" not in clean[-120:]:
            clean = clean.rstrip() + "\n$$$$\n"
        return clean
    selected = _dict(ctx.get("selected"))
    smiles = selected.get("smiles") or _dict(ctx.get("inspection")).get("smiles") or ctx.get("smiles") or ctx.get("seed_smiles")
    if not smiles:
        return None
    mol = mol_from_smiles(str(smiles))
    if mol is None:
        return None
    name = _clean(selected.get("name") or ctx.get("name") or "BioForge ligand", 60)
    mol.SetProp("_Name", name)
    mol.SetProp("SMILES", str(smiles))
    for key in ("target", "label"):
        if ctx.get(key):
            mol.SetProp(key.upper(), _clean(ctx.get(key), 80))
    return Chem.MolToMolBlock(mol) + "\n>  <NAME>\n" + name + "\n\n>  <SMILES>\n" + str(smiles) + "\n\n$$$$\n"


def _sdf(lab: str, ctx: dict[str, Any]) -> bytes:
    if lab not in {"hit-to-lead", "mutation-docking"}:
        raise UnsupportedFormat(f"SDF is not available for '{lab}'")
    text = _sdf_text(ctx)
    if not text:
        raise UnsupportedFormat("no docked ligand or SMILES is available for SDF export")
    return text.encode("utf-8")


def _complex_pdb(protein_pdb: str, ligand_sdf: str) -> str:
    protein = _ascii(protein_pdb, 2_000_000).replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in protein.split("\n"):
        if line.startswith(("END", "CONECT")):
            continue
        if line.strip():
            lines.append(line)
    if not any(line.startswith(("ATOM", "HETATM")) for line in lines):
        raise UnsupportedFormat("the protein PDB does not contain atom records")
    lines.append("TER")

    ligand = None
    try:
        block = _ascii(ligand_sdf, 1_500_000).split("$$$$")[0]
        ligand = Chem.MolFromMolBlock(block, sanitize=False, removeHs=False)
    except Exception:
        ligand = None
    if ligand is not None and ligand.GetNumAtoms() > 0:
        conf = ligand.GetConformer()
        for index, atom in enumerate(ligand.GetAtoms(), start=1):
            pos = conf.GetAtomPosition(index - 1)
            name = atom.GetSymbol() + str(index)
            if len(name) > 4:
                name = atom.GetSymbol() + str(index % 1000)
            element = atom.GetSymbol()[:2].rjust(2)
            lines.append(
                f"HETATM{index:5d} {name:<4s} LIG L   1    "
                f"{pos.x:8.3f}{pos.y:8.3f}{pos.z:8.3f}{1.00:6.2f}{0.00:6.2f}          {element}"
            )
    lines.append("END")
    return "\n".join(lines) + "\n"


def _pdb(lab: str, ctx: dict[str, Any]) -> bytes:
    if lab not in {"mutation-docking", "hit-to-lead"}:
        raise UnsupportedFormat(f"PDB is not available for '{lab}'")
    protein = ctx.get("protein_pdb")
    if not isinstance(protein, str) or not protein.strip():
        raise UnsupportedFormat("no aligned protein structure is available for PDB export")
    ligand = ctx.get("ligand_sdf")
    if isinstance(ligand, str) and ligand.strip():
        return _complex_pdb(protein, ligand).encode("utf-8")
    clean = _ascii(protein, 2_500_000)
    if "END" not in clean[-80:]:
        clean = clean.rstrip() + "\nEND\n"
    return clean.encode("utf-8")
