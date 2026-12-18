import { useEffect, useRef, useState } from "react";
import { Atom, Box, Download, Pause, Play, RotateCcw, Sparkles } from "lucide-react";
import type { ContactRow } from "@/lib/api";
import { cn } from "@/lib/utils";


let molLibraryPromise: Promise<void> | null = null;

function ensureMolLibrary(): Promise<void> {
  if (window.$3Dmol) return Promise.resolve();
  if (molLibraryPromise) return molLibraryPromise;
  molLibraryPromise = new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://cdnjs.cloudflare.com/ajax/libs/3Dmol/3.0.0/3Dmol-min.js";
    script.async = true;
    script.dataset.bioforgeMol = "true";
    script.onload = () => resolve();
    script.onerror = () => {
      script.remove();
      molLibraryPromise = null;
      reject(new Error("3Dmol.js failed to load from the CDN."));
    };
    document.head.appendChild(script);
  });
  return molLibraryPromise;
}

type Vec3 = [number, number, number];

function lerp3(start: Vec3, end: Vec3, t: number): Vec3 {
  return [start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t, start[2] + (end[2] - start[2]) * t];
}

function addDashedCylinder(viewer: any, start: Vec3, end: Vec3, color: string, radius: number, dashes = 7) {
  const count = Math.max(3, dashes);
  for (let index = 0; index < count; index += 1) {
    const t0 = (index + 0.06) / count;
    const t1 = (index + 0.58) / count;
    const from = lerp3(start, end, t0);
    const to = lerp3(start, end, t1);
    viewer.addCylinder({
      start: { x: from[0], y: from[1], z: from[2] },
      end: { x: to[0], y: to[1], z: to[2] },
      radius,
      color,
      fromCap: 1,
      toCap: 1,
    });
  }
}

function paintContacts(viewer: any, rows: ContactRow[], selectedId: string | null, dark: boolean) {
  if (!rows.length) return;
  const selected = rows.find((row) => row.id === selectedId) ?? null;
  const show = rows.slice(0, 5);
  if (selected && !show.some((row) => row.id === selected.id)) show.push(selected);

  show.forEach((row, index) => {
    const active = row.id === selectedId;
    const color = active ? (dark ? "#A5F3FC" : "#7C6CF6") : dark ? "#38BDF8" : "#0F766E";
    const radius = active ? 0.075 : 0.045;
    addDashedCylinder(viewer, row.protein_xyz, row.ligand_xyz, color, radius, active ? 9 : 7);
    viewer.addSphere({
      center: { x: row.protein_xyz[0], y: row.protein_xyz[1], z: row.protein_xyz[2] },
      radius: active ? 0.19 : 0.11,
      color,
      opacity: 0.95,
    });
    viewer.addSphere({
      center: { x: row.ligand_xyz[0], y: row.ligand_xyz[1], z: row.ligand_xyz[2] },
      radius: active ? 0.17 : 0.1,
      color,
      opacity: 0.95,
    });
    const middle = lerp3(row.protein_xyz, row.ligand_xyz, 0.5);
    const stagger = (index % 3) * 0.42;
    viewer.addLabel(row.distance.toFixed(2) + " Å", {
      position: { x: middle[0], y: middle[1] + 0.28 + stagger, z: middle[2] },
      fontColor: active ? (dark ? "#E0F2FE" : "#4C1D95") : dark ? "#7DD3FC" : "#0F766E",
      backgroundColor: dark ? "#071014" : "#FFFFFF",
      backgroundOpacity: 0.9,
      fontSize: active ? 10 : 9,
      borderThickness: 1,
      borderColor: active ? (dark ? "#38BDF8" : "#7C6CF6") : dark ? "#164E63" : "#99F6E4",
      inFront: true,
    });
  });
}

type Insight = { title: string; body: string; badge?: string };

type Props = {
  pdb: string;
  sdf?: string | null;
  height?: number;
  highlightResi?: number | null;
  highlightLabel?: string;
  highlightColor?: string;
  colorMode?: "plddt" | "spectrum" | "chain";
  title?: string;
  meta?: string;
  accent?: "cyan" | "coral";
  contacts?: ContactRow[];
  selectedContactId?: string | null;
  insight?: Insight | null;
  className?: string;
  structureFormat?: "pdb" | "mmcif";
  autoSpin?: boolean;
};

export function MolViewer3D({
  pdb,
  sdf,
  height = 420,
  highlightResi = null,
  highlightLabel = "",
  highlightColor = "#7C6CF6",
  colorMode = "spectrum",
  title = "",
  meta = "",
  accent = "cyan",
  contacts = [],
  selectedContactId = null,
  insight = null,
  className,
  structureFormat = "pdb",
  autoSpin = false,
}: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  const viewerRef = useRef<any>(null);
  const paintRef = useRef<(() => void) | null>(null);
  const sticksRef = useRef(true);
  const contactsRef = useRef<ContactRow[]>(contacts);
  const selectedContactRef = useRef<string | null>(selectedContactId);
  const highlightResiRef = useRef<number | null>(highlightResi);
  const highlightLabelRef = useRef(highlightLabel);
  const highlightColorRef = useRef(highlightColor);
  const [surface, setSurface] = useState(false);
  const [spin, setSpin] = useState(autoSpin);
  const [sticks, setSticks] = useState(true);
  const [showContacts, setShowContacts] = useState(true);
  const showContactsRef = useRef(true);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [epoch, setEpoch] = useState(0);
  const [libraryReady, setLibraryReady] = useState(false);

  useEffect(() => {
    const observer = new MutationObserver(() => setEpoch((value) => value + 1));
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let active = true;
    ensureMolLibrary()
      .then(() => {
        if (active) setLibraryReady(true);
      })
      .catch((exc) => {
        if (active) setError(exc instanceof Error ? exc.message : "3Dmol.js failed to load.");
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!libraryReady) return;
    const host = hostRef.current;
    if (!host) return;
    const win = window as Window;
    if (!win.$3Dmol) return;
    setError(null);
    setReady(false);
    const dark =
      document.documentElement.dataset.theme === "dark" ||
      document.documentElement.classList.contains("dark");
    const viewerBackground = dark ? "#09090B" : "#F8FAFC";
    const viewer = win.$3Dmol.createViewer(host, { backgroundColor: viewerBackground, antialias: true });
    viewerRef.current = viewer;
    try {
      viewer.setBackgroundColor(viewerBackground);
    } catch {
      /* background fallback below still applies */
    }
    host.style.background = viewerBackground;

    try {
      const model = viewer.addModel(pdb, structureFormat === "mmcif" ? "cif" : "pdb");
      let ligand: any = null;
      if (sdf) {
        try {
          ligand = viewer.addModel(sdf, "sdf");
        } catch {
          ligand = null;
        }
      }

      const proteinStyle = () => {
        const opacity = ligand ? 0.78 : 1;
        if (colorMode === "spectrum") {
          return {
            cartoon: {
              colorfunc: (atom: any) =>
                atom.ss === "h" ? (dark ? "#14B8A6" : "#0F766E") : atom.ss === "s" ? (dark ? "#818CF8" : "#7C6CF6") : dark ? "#38BDF8" : "#7DD3FC",
              opacity,
            },
          };
        }
        if (colorMode === "chain") return { cartoon: { colorscheme: "chain", opacity } };
        return { cartoon: { colorscheme: { prop: "b", gradient: "roygb", min: 50, max: 90 }, opacity } };
      };

      const paint = () => {
        try {
          viewer.setBackgroundColor(viewerBackground);
        } catch {
          /* ignore */
        }
        viewer.removeAllLabels();
        viewer.removeAllShapes();
        viewer.setStyle({ model: 0 }, proteinStyle());
        if (ligand) {
          viewer.setStyle(
            { model: 1 },
            sticksRef.current
              ? { stick: { radius: 0.2, colorscheme: "Jmol" }, sphere: { radius: 0.24, colorscheme: "Jmol" } }
              : { stick: { radius: 0.16, colorscheme: "Jmol" } }
          );
        }
        const activeHighlight = highlightResiRef.current;
        if (activeHighlight != null) {
          viewer.setStyle(
            { model: 0, resi: String(activeHighlight) },
            { cartoon: { color: highlightColorRef.current }, stick: { color: highlightColorRef.current, radius: 0.22 } }
          );
          try {
            const atoms = model.selectedAtoms({ resi: String(activeHighlight) });
            if (atoms.length) {
              const atom = atoms[Math.floor(atoms.length / 2)];
              viewer.addLabel(highlightLabelRef.current || "RES " + activeHighlight, {
                position: { x: atom.x, y: atom.y + 1.4, z: atom.z },
                fontColor: highlightColorRef.current,
                backgroundColor: dark ? "#071014" : "#FFFFFF",
                backgroundOpacity: 0.92,
                fontSize: 10,
                borderThickness: 1,
                borderColor: highlightColorRef.current,
              });
            }
          } catch {
            /* labels are optional */
          }
        }

        if (showContactsRef.current) {
          paintContacts(viewer, contactsRef.current, selectedContactRef.current, dark);
        }

        const selected = contactsRef.current.find((row) => row.id === selectedContactRef.current);
        if (selected) {
          try {
            viewer.zoomTo({ model: 0, chain: selected.chain, resi: String(selected.resi) });
            viewer.zoom(0.5);
          } catch {
            viewer.zoomTo();
          }
        } else {
          viewer.zoomTo();
        }
        viewer.render();
      };

      paintRef.current = paint;
      paint();
      setReady(true);

      const resize = () => {
        viewer.resize();
        viewer.render();
      };
      const observer = new ResizeObserver(resize);
      observer.observe(host);
      const timer = window.setTimeout(resize, 120);

      return () => {
        window.clearTimeout(timer);
        observer.disconnect();
        viewer.spin(false);
        try {
          viewer.removeAllSurfaces();
          viewer.removeAllLabels();
          viewer.clear();
        } catch {
          /* already disposed */
        }
        host.innerHTML = "";
        viewerRef.current = null;
        paintRef.current = null;
      };
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Unable to render the structure.");
      return;
    }
  }, [pdb, sdf, colorMode, epoch, structureFormat, libraryReady]);

  useEffect(() => {
    contactsRef.current = contacts;
    selectedContactRef.current = selectedContactId;
    highlightResiRef.current = highlightResi;
    highlightLabelRef.current = highlightLabel;
    highlightColorRef.current = highlightColor;
  }, [contacts, selectedContactId, highlightResi, highlightLabel, highlightColor]);

  useEffect(() => {
    if (!ready) return;
    paintRef.current?.();
  }, [contacts, selectedContactId, highlightResi, highlightLabel, highlightColor, ready]);

  useEffect(() => {
    if (!ready) return;
    sticksRef.current = sticks;
    paintRef.current?.();
  }, [sticks, ready]);

  useEffect(() => {
    if (!ready) return;
    showContactsRef.current = showContacts;
    paintRef.current?.();
  }, [showContacts, ready]);

  useEffect(() => {
    const viewer = viewerRef.current;
    if (!viewer || !ready) return;
    const dark = document.documentElement.classList.contains("dark");
    if (surface) {
      try {
        viewer.addSurface(window.$3Dmol.SurfaceType.VDW, { opacity: 0.4, color: dark ? "#38BDF8" : "#94A3B8" }, { model: 0 });
      } catch {
        /* surface is optional */
      }
    } else {
      viewer.removeAllSurfaces();
    }
    viewer.render();
  }, [surface, ready]);

  useEffect(() => {
    const viewer = viewerRef.current;
    if (!viewer || !ready) return;
    if (spin) viewer.spin("y", 0.35, true);
    else viewer.spin(false);
    viewer.render();
    return () => {
      try {
        viewer.spin(false);
      } catch {
        /* viewer already gone */
      }
    };
  }, [spin, ready]);

  function reset() {
    const viewer = viewerRef.current;
    if (!viewer) return;
    setSurface(false);
    setSpin(autoSpin);
    setSticks(true);
    setShowContacts(true);
    sticksRef.current = true;
    showContactsRef.current = true;
    if (autoSpin) viewer.spin("y", 0.35, true);
    else viewer.spin(false);
    viewer.removeAllSurfaces();
    paintRef.current?.();
  }

  const dockButton =
    "grid h-9 w-9 place-items-center rounded-full border border-hairline bg-panel/92 text-muted shadow-sm backdrop-blur transition-colors hover:text-ink";
  const labelButton =
    "inline-flex items-center gap-1 rounded-md border border-hairline bg-panel/92 px-2 py-1 font-mono text-[9px] uppercase tracking-[0.12em] text-muted shadow-sm backdrop-blur transition-colors hover:text-ink";

  function cycleStyle() {
    if (sticks) {
      setSticks(false);
      setSurface(true);
    } else {
      setSticks(true);
      setSurface(false);
    }
  }

  function downloadPdb() {
    const isCif = structureFormat === "mmcif";
    const blob = new Blob([pdb], { type: isCif ? "chemical/x-mmcif" : "chemical/x-pdb" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = (title || "bioforge-structure").replace(/[^a-z0-9._-]+/gi, "-") + (isCif ? ".cif" : ".pdb");
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  return (
    <div className={cn("relative overflow-hidden rounded-[18px] border border-hairline bg-canvas", className)} style={{ height }}>
      <div ref={hostRef} data-testid="3dmol-host" className="absolute inset-0" />

      {!ready && !error && (
        <div className="absolute inset-0 grid place-items-center">
          <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.2em] text-muted">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent" /> Loading structure
          </div>
        </div>
      )}
      {error && (
        <div className="absolute inset-0 grid place-items-center px-6 text-center">
          <div className="text-xs text-alert">{error}</div>
        </div>
      )}

      <div className="pointer-events-none absolute left-4 top-4 flex items-center gap-2 rounded-full border border-hairline bg-panel/85 px-2.5 py-1 backdrop-blur">
        <span className={cn("h-1.5 w-1.5 rounded-full", accent === "coral" ? "bg-alert" : "bg-accent")} />
        <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">3Dmol.js · cartoon</span>
      </div>

      <div className="absolute bottom-4 right-4 flex items-center gap-1.5">
        <button
          type="button"
          onClick={() => setSpin((value) => !value)}
          aria-label={spin ? "Pause 3D rotation" : "Start 3D rotation"}
          aria-pressed={spin}
          title={spin ? "Pause auto-rotation" : "Start gentle auto-rotation"}
          className={cn(labelButton, spin && "text-accent-strong")}
        >
          {spin ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          {spin ? "Pause" : "Spin"}
        </button>
        <button type="button" onClick={cycleStyle} title="Cycle cartoon+sticks / sticks+surface" className={labelButton}>
          <Atom className="h-3.5 w-3.5" /> Style
        </button>
        {contacts.length > 0 && (
          <button
            type="button"
            onClick={() => setShowContacts((value) => !value)}
            aria-pressed={showContacts}
            title="Toggle H-bond cylinders"
            className={cn(labelButton, showContacts && "text-accent-strong")}
          >
            <Sparkles className="h-3.5 w-3.5" /> H-Bonds
          </button>
        )}
        <button type="button" onClick={reset} title="Reset view" className={labelButton}>
          <RotateCcw className="h-3.5 w-3.5" /> Reset
        </button>
        <button
          type="button"
          onClick={downloadPdb}
          title={structureFormat === "mmcif" ? "Download mmCIF" : "Download PDB"}
          className={labelButton}
        >
          <Download className="h-3.5 w-3.5" /> {structureFormat === "mmcif" ? "CIF" : "PDB"}
        </button>
      </div>

      {insight && (
        <div className="pointer-events-none absolute bottom-16 left-4 w-[252px] rounded-xl glass p-3 shadow-sm">
          <div className="flex items-center gap-1.5 font-mono text-[8px] uppercase tracking-[0.18em] text-muted">
            <Sparkles className="h-3 w-3 text-accent-strong" /> {insight.title}
          </div>
          <p className="mt-1.5 text-[10.5px] leading-4 text-ink/90">{insight.body}</p>
          {insight.badge && (
            <div className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-safe/30 bg-safe/10 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.12em] text-safe">
              <span className="h-1 w-1 rounded-full bg-safe" /> {insight.badge}
            </div>
          )}
        </div>
      )}

      {(title || meta) && (
        <div className="pointer-events-none absolute bottom-4 left-4 max-w-[45%]">
          {title && <div className="text-[10px] font-medium text-ink/80">{title}</div>}
          {meta && <div className="mt-0.5 font-mono text-[8.5px] uppercase tracking-[0.08em] text-muted">{meta}</div>}
        </div>
      )}
    </div>
  );
}
