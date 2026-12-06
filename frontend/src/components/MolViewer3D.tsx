import { useEffect, useRef, useState } from "react";
import { Box, Pause, Play, RotateCcw } from "lucide-react";
import { cn } from "@/lib/utils";

type Props = {
  pdb: string;
  sdf?: string | null;
  height?: number;
  highlightResi?: number | null;
  highlightLabel?: string;
  colorMode?: "plddt" | "spectrum" | "chain";
  title?: string;
  meta?: string;
  accent?: "cyan" | "coral";
  className?: string;
};

export function MolViewer3D({
  pdb,
  sdf,
  height = 420,
  highlightResi = null,
  highlightLabel = "",
  colorMode = "spectrum",
  title = "",
  meta = "",
  accent = "cyan",
  className,
}: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  const viewerRef = useRef<any>(null);
  const paintRef = useRef<(() => void) | null>(null);
  const sticksRef = useRef(true);
  const [surface, setSurface] = useState(false);
  const [spin, setSpin] = useState(false);
  const [sticks, setSticks] = useState(true);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    const win = window as Window;
    if (!win.$3Dmol) {
      setError("3Dmol.js failed to load from the CDN.");
      return;
    }
    setError(null);
    setReady(false);
    const viewer = win.$3Dmol.createViewer(host, { backgroundColor: "#09090B", antialias: true });
    viewerRef.current = viewer;

    try {
      const model = viewer.addModel(pdb, "pdb");
      let ligand: any = null;
      if (sdf) {
        try {
          ligand = viewer.addModel(sdf, "sdf");
        } catch {
          ligand = null;
        }
      }

      const proteinStyle = () => {
        const opacity = ligand ? 0.7 : 1;
        if (colorMode === "spectrum") return { cartoon: { color: "spectrum", opacity } };
        if (colorMode === "chain") return { cartoon: { colorscheme: "chain", opacity } };
        return { cartoon: { colorscheme: { prop: "b", gradient: "roygb", min: 50, max: 90 }, opacity } };
      };

      const paint = () => {
        viewer.removeAllLabels();
        viewer.setStyle({ model: 0 }, proteinStyle());
        if (ligand) {
          viewer.setStyle(
            { model: 1 },
            sticksRef.current
              ? { stick: { radius: 0.24, colorscheme: "cyanCarbon" }, sphere: { radius: 0.3, colorscheme: "cyanCarbon" } }
              : { stick: { radius: 0.18, colorscheme: "cyanCarbon" } }
          );
        }
        if (highlightResi != null) {
          viewer.setStyle(
            { model: 0, resi: String(highlightResi) },
            { cartoon: { color: "#F43F5E" }, stick: { color: "#F43F5E", radius: 0.22 } }
          );
          try {
            const atoms = model.selectedAtoms({ resi: String(highlightResi) });
            if (atoms.length) {
              const atom = atoms[Math.floor(atoms.length / 2)];
              viewer.addLabel(highlightLabel || "RES " + highlightResi, {
                position: { x: atom.x, y: atom.y + 1.5, z: atom.z },
                fontColor: "#F43F5E",
                backgroundColor: "#09090B",
                backgroundOpacity: 0.78,
                fontSize: 11,
                borderThickness: 1,
                borderColor: "#F43F5E",
              });
            }
          } catch {
            /* labels are optional */
          }
        }
        viewer.zoomTo();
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
  }, [pdb, sdf, colorMode, highlightResi, highlightLabel]);

  useEffect(() => {
    if (!ready) return;
    sticksRef.current = sticks;
    paintRef.current?.();
  }, [sticks, ready]);

  useEffect(() => {
    const viewer = viewerRef.current;
    if (!viewer || !ready) return;
    if (surface) {
      try {
        viewer.addSurface(window.$3Dmol.SurfaceType.VDW, { opacity: 0.55, color: "#38BDF8" }, { model: 0 });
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
    viewer.spin(spin);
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
    setSpin(false);
    setSticks(false);
    sticksRef.current = false;
    viewer.spin(false);
    viewer.removeAllSurfaces();
    paintRef.current?.();
  }

  return (
    <div className={cn("relative overflow-hidden rounded-xl border border-hairline bg-canvas", className)} style={{ height }}>
      <div ref={hostRef} className="absolute inset-0" />
      {!ready && !error && (
        <div className="absolute inset-0 grid place-items-center">
          <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.2em] text-zinc-600">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent" /> Loading structure
          </div>
        </div>
      )}
      {error && (
        <div className="absolute inset-0 grid place-items-center px-6 text-center">
          <div className="text-xs text-alert">{error}</div>
        </div>
      )}

      <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between gap-3 p-3">
        <div className="pointer-events-auto glass rounded-lg px-2.5 py-1.5">
          <div className="font-mono text-[9px] uppercase tracking-[0.18em] text-zinc-500">3Dmol.js</div>
          <div className={cn("mt-0.5 font-mono text-[10px]", accent === "coral" ? "text-alert" : "text-accent")}>
            Cartoon · sticks
          </div>
        </div>
        <div className="pointer-events-auto glass flex items-center gap-0.5 rounded-lg p-1">
          <button
            type="button"
            onClick={() => setSurface((value) => !value)}
            className={cn("rounded-md px-2 py-1 font-mono text-[9px] uppercase tracking-wide transition-colors", surface ? "bg-accent/15 text-accent" : "text-zinc-500 hover:text-ink")}
          >
            <Box className="mr-1 inline h-3 w-3" /> Surface
          </button>
          <button
            type="button"
            onClick={() => setSticks((value) => !value)}
            className={cn("rounded-md px-2 py-1 font-mono text-[9px] uppercase tracking-wide transition-colors", sticks ? "bg-accent/15 text-accent" : "text-zinc-500 hover:text-ink")}
          >
            Sticks
          </button>
          <button
            type="button"
            onClick={() => setSpin((value) => !value)}
            className={cn("rounded-md px-2 py-1 font-mono text-[9px] uppercase tracking-wide transition-colors", spin ? "bg-accent/15 text-accent" : "text-zinc-500 hover:text-ink")}
          >
            {spin ? <Pause className="mr-1 inline h-3 w-3" /> : <Play className="mr-1 inline h-3 w-3" />} Spin
          </button>
          <button
            type="button"
            onClick={reset}
            className="rounded-md px-2 py-1 font-mono text-[9px] uppercase tracking-wide text-zinc-500 transition-colors hover:text-ink"
          >
            <RotateCcw className="mr-1 inline h-3 w-3" /> Reset
          </button>
        </div>
      </div>

      {(title || meta) && (
        <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-canvas via-canvas/70 to-transparent p-3 pt-10">
          {title && <div className="text-xs font-medium text-ink">{title}</div>}
          {meta && <div className="mt-0.5 font-mono text-[10px] text-zinc-500">{meta}</div>}
        </div>
      )}
    </div>
  );
}
