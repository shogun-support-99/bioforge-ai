"""3Dmol.js v3.0.0 WebGL viewer for BioForge AI.

RAM-conscious defaults (important on a 4 GB laptop viewing the app remotely):
  * Cartoon + ligand sticks only; no molecular surface on load.
  * Spin off by default.
  * One iframe per view; surfaces are opt-in via the HUD.

The viewer is a pure client-side HTML component: Streamlit only ships the PDB
and SDF strings, and 3Dmol renders them in the browser.
"""

from __future__ import annotations

import json
from typing import Any

import streamlit.components.v1 as components

CDN_3DMOL = "https://cdnjs.cloudflare.com/ajax/libs/3Dmol/3.0.0/3Dmol-min.js"

_CSS = """
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #060913; }
.bf-wrap {
  position: relative; width: 100%; background: #060913;
  border: 1px solid rgba(0, 240, 255, 0.22);
  border-radius: 14px; overflow: hidden;
  box-shadow: 0 0 24px rgba(0, 240, 255, 0.08) inset;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}
.bf-canvas { width: 100%; height: 100%; position: relative; }
.bf-hud {
  position: absolute; top: 10px; left: 10px; z-index: 20;
  display: flex; flex-wrap: wrap; gap: 6px; max-width: calc(100% - 20px);
}
.bf-btn {
  appearance: none; cursor: pointer;
  background: rgba(6, 9, 19, 0.78);
  color: #9fdcff; border: 1px solid rgba(0, 240, 255, 0.28);
  border-radius: 7px; padding: 5px 9px;
  font: 600 10px/1.2 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  letter-spacing: 0.08em; text-transform: uppercase;
  backdrop-filter: blur(6px);
  transition: all 120ms ease;
}
.bf-btn:hover { border-color: #00F0FF; color: #e9fdff; }
.bf-btn.on {
  background: rgba(0, 240, 255, 0.16); color: #00F0FF;
  border-color: #00F0FF; box-shadow: 0 0 10px rgba(0, 240, 255, 0.35);
}
.bf-title {
  position: absolute; top: 10px; right: 12px; z-index: 20;
  color: #7fe9ff; font: 600 10px/1.4 ui-monospace, Menlo, monospace;
  letter-spacing: 0.14em; text-transform: uppercase;
  background: rgba(6, 9, 19, 0.72); padding: 4px 8px;
  border: 1px solid rgba(0, 240, 255, 0.2); border-radius: 6px;
}
.bf-meta {
  position: absolute; left: 10px; bottom: 9px; z-index: 20;
  color: #6ea8bd; font: 500 10px/1.4 ui-monospace, Menlo, monospace;
  letter-spacing: 0.06em; background: rgba(6, 9, 19, 0.7);
  padding: 4px 8px; border-radius: 6px;
  border: 1px solid rgba(0, 240, 255, 0.12);
}
.bf-legend {
  position: absolute; right: 10px; bottom: 9px; z-index: 20;
  display: flex; gap: 10px; align-items: center;
  color: #8fb6c6; font: 500 10px/1.4 ui-monospace, Menlo, monospace;
  background: rgba(6, 9, 19, 0.7); padding: 4px 8px;
  border-radius: 6px; border: 1px solid rgba(0, 240, 255, 0.12);
}
.bf-swatch { width: 8px; height: 8px; border-radius: 2px; display: inline-block; margin-right: 4px; }
.bf-error {
  position: absolute; inset: 0; display: flex; align-items: center;
  justify-content: center; color: #EF4444; font: 600 12px ui-monospace, monospace;
}
"""


def build_viewer_html(
    protein_pdb: str,
    ligand_sdf: str | None = None,
    highlight_resi: int | str | None = None,
    highlight_label: str | None = None,
    height: int = 480,
    color_mode: str = "plddt",
    show_surface: bool = False,
    spin: bool = False,
    title: str | None = None,
    meta: str | None = None,
) -> str:
    """Return the standalone HTML for one viewer (no Streamlit calls)."""
    pdb_json = json.dumps(protein_pdb or "")
    sdf_json = json.dumps(ligand_sdf or "")
    resi_json = json.dumps(str(highlight_resi)) if highlight_resi not in (None, "") else "null"
    label_json = json.dumps(highlight_label or (f"RES {highlight_resi}" if highlight_resi not in (None, "") else ""))
    title_json = json.dumps(title or "")
    meta_json = json.dumps(meta or "")
    color_json = json.dumps(color_mode or "plddt")
    surface_js = "true" if show_surface else "false"
    spin_js = "true" if spin else "false"

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8" />
<style>{_CSS}</style>
<script src="{CDN_3DMOL}"></script>
</head>
<body>
<div class="bf-wrap" style="height:{height}px">
  <div id="bf-canvas" class="bf-canvas"></div>
  <div class="bf-hud">
    <button class="bf-btn on" data-act="cartoon">Cartoon</button>
    <button class="bf-btn" data-act="surface">Surface</button>
    <button class="bf-btn" data-act="sticks">Sticks</button>
    <button class="bf-btn" data-act="spin">Spin</button>
    <button class="bf-btn" data-act="reset">Reset</button>
  </div>
  <div class="bf-title" id="bf-title"></div>
  <div class="bf-meta" id="bf-meta"></div>
  <div class="bf-legend">
    <span><span class="bf-swatch" style="background:#00F0FF"></span>pLDDT</span>
    <span><span class="bf-swatch" style="background:#EF4444"></span>mutant</span>
  </div>
</div>
<script>
(function () {{
  const pdb = {pdb_json};
  const sdf = {sdf_json};
  const highlightResi = {resi_json};
  const highlightLabel = {label_json};
  const title = {title_json};
  const meta = {meta_json};
  const colorMode = {color_json};
  const startSurface = {surface_js};
  const startSpin = {spin_js};

  const wrap = document.querySelector('.bf-wrap');
  const el = document.getElementById('bf-canvas');
  document.getElementById('bf-title').textContent = title;
  document.getElementById('bf-meta').textContent = meta;

  if (typeof $3Dmol === 'undefined') {{
    el.innerHTML = '<div class="bf-error">3Dmol.js failed to load (offline CDN?)</div>';
    return;
  }}
  if (!pdb || pdb.indexOf('ATOM') === -1) {{
    el.innerHTML = '<div class="bf-error">No protein structure supplied</div>';
    return;
  }}

  const viewer = $3Dmol.createViewer(el, {{ backgroundColor: '#060913', antialias: true }});
  const model = viewer.addModel(pdb, 'pdb');
  let ligandModel = null;
  if (sdf) {{
    try {{ ligandModel = viewer.addModel(sdf, 'sdf'); }} catch (e) {{ ligandModel = null; }}
  }}

  const plddtStyle = {{ cartoon: {{ colorscheme: {{ prop: 'b', gradient: 'roygb', min: 50, max: 90 }} }} }};
  const spectrumStyle = {{ cartoon: {{ color: 'spectrum' }} }};
  const chainStyle = {{ cartoon: {{ colorscheme: 'chain' }} }};
  function proteinStyle() {{
    if (colorMode === 'spectrum') return spectrumStyle;
    if (colorMode === 'chain') return chainStyle;
    return plddtStyle;
  }}

  let surfaceOn = false;
  let spinOn = startSpin;

  function paintBase() {{
    viewer.setStyle({{ model: 0 }}, proteinStyle());
    if (ligandModel !== null) {{
      viewer.setStyle({{ model: 1 }}, {{ stick: {{ radius: 0.16, colorscheme: 'cyanCarbon' }} }});
    }}
    if (highlightResi !== null) {{
      viewer.setStyle(
        {{ model: 0, resi: highlightResi }},
        {{ cartoon: {{ color: '#EF4444' }}, stick: {{ color: '#EF4444', radius: 0.22 }} }}
      );
      try {{
        const atoms = model.selectedAtoms({{ resi: highlightResi }});
        if (atoms.length) {{
          const a = atoms[Math.floor(atoms.length / 2)];
          viewer.addLabel(highlightLabel, {{
            position: {{ x: a.x, y: a.y + 1.5, z: a.z }},
            fontColor: '#EF4444', backgroundColor: '#060913',
            backgroundOpacity: 0.72, fontSize: 11, borderThickness: 1,
            borderColor: '#EF4444'
          }});
        }}
      }} catch (e) {{ /* label is optional */ }}
    }}
    viewer.zoomTo();
    viewer.render();
  }}

  function syncButtons() {{
    document.querySelectorAll('.bf-btn').forEach(function (b) {{
      const act = b.dataset.act;
      if (act === 'surface') b.classList.toggle('on', surfaceOn);
      else if (act === 'spin') b.classList.toggle('on', spinOn);
    }});
  }}

  function toggleSurface() {{
    if (surfaceOn) {{
      viewer.removeAllSurfaces();
      surfaceOn = false;
    }} else {{
      viewer.addSurface($3Dmol.SurfaceType.VDW, {{ opacity: 0.65, color: '#00F0FF' }}, {{ model: 0 }});
      surfaceOn = true;
    }}
    viewer.render();
    syncButtons();
  }}

  document.querySelectorAll('.bf-btn').forEach(function (btn) {{
    btn.addEventListener('click', function () {{
      const act = btn.dataset.act;
      if (act === 'cartoon') {{
        if (surfaceOn) {{ viewer.removeAllSurfaces(); surfaceOn = false; }}
        paintBase();
      }} else if (act === 'surface') {{
        toggleSurface();
      }} else if (act === 'sticks') {{
        if (ligandModel !== null) {{
          viewer.setStyle({{ model: 1 }}, {{ stick: {{ radius: 0.24, colorscheme: 'cyanCarbon' }}, sphere: {{ radius: 0.3, opacity: 0.55 }} }});
        }}
        viewer.setStyle({{ model: 0 }}, {{ cartoon: proteinStyle().cartoon, stick: {{ radius: 0.12, colorscheme: 'grayCarbon' }} }});
        viewer.render();
      }} else if (act === 'spin') {{
        spinOn = !spinOn;
        viewer.spin(spinOn);
        syncButtons();
      }} else if (act === 'reset') {{
        if (surfaceOn) {{ viewer.removeAllSurfaces(); surfaceOn = false; }}
        spinOn = false;
        viewer.spin(false);
        viewer.removeAllLabels();
        paintBase();
        syncButtons();
      }}
    }});
  }});

  paintBase();
  if (startSurface) toggleSurface();
  if (startSpin) viewer.spin(true);
  syncButtons();

  window.addEventListener('resize', function () {{ viewer.resize(); viewer.render(); }});
}})();
</script>
</body></html>"""


def render_3dmol(
    protein_pdb: str,
    ligand_sdf: str | None = None,
    highlight_resi: int | str | None = None,
    highlight_label: str | None = None,
    height: int = 480,
    color_mode: str = "plddt",
    show_surface: bool = False,
    spin: bool = False,
    title: str | None = None,
    meta: str | None = None,
) -> None:
    """Render the viewer in Streamlit.

    Defaults are deliberately light: no surface, no spin.
    """
    html = build_viewer_html(
        protein_pdb=protein_pdb,
        ligand_sdf=ligand_sdf,
        highlight_resi=highlight_resi,
        highlight_label=highlight_label,
        height=height,
        color_mode=color_mode,
        show_surface=show_surface,
        spin=spin,
        title=title,
        meta=meta,
    )
    components.html(html, height=height + 4, scrolling=False)
