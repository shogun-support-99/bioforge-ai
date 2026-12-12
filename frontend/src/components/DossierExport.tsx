import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Box, FileCode2, FileDown, FileText, Loader2, Table2 } from "lucide-react";
import {
  api,
  type DossierFormat,
  type DossierLab,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

const FORMAT_META: Record<DossierFormat, { label: string; hint: string; icon: typeof FileText }> = {
  pdf: { label: "Research dossier", hint: "2-page PDF", icon: FileText },
  sdf: { label: "Ligand structure", hint: "SDF", icon: FileCode2 },
  pdb: { label: "Aligned complex", hint: "PDB", icon: Box },
  csv: { label: "Data table", hint: "CSV", icon: Table2 },
};

type DossierExportProps = {
  lab: DossierLab;
  formats: DossierFormat[];
  context: Record<string, unknown>;
  title?: string;
  disabled?: boolean;
  className?: string;
};

export function DossierExport({
  lab,
  formats,
  context,
  title,
  disabled = false,
  className,
}: DossierExportProps) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<DossierFormat | null>(null);
  const [error, setError] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: MouseEvent) {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  async function handleDownload(format: DossierFormat) {
    setBusy(format);
    setError(null);
    try {
      const { blob, filename } = await api.dossier({ lab, format, title, context });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 5000);
      setOpen(false);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Export failed.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div ref={root} className={cn("relative", className)}>
      <Button
        variant="secondary"
        size="sm"
        data-dossier-export="true"
        onClick={() => {
          setOpen((value) => !value);
          setError(null);
        }}
        disabled={disabled || busy !== null}
        aria-haspopup="menu"
        aria-expanded={open}
        title="Export the current lab state"
      >
        {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileDown className="h-3.5 w-3.5" />}
        {busy ? "Building..." : "Export"}
      </Button>

      {open && (
        <div
          role="menu"
          className="absolute right-0 z-50 mt-2 w-64 overflow-hidden rounded-lg border border-hairline bg-panel shadow-panel"
        >
          <div className="border-b border-hairline px-3 py-2.5">
            <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-zinc-500">
              Server-side export
            </p>
            <p className="mt-1 text-[10px] leading-4 text-zinc-500">
              Current state · ReportLab PDF or raw artifact
            </p>
          </div>
          <div className="p-1">
            {formats.map((format) => {
              const meta = FORMAT_META[format];
              const Icon = meta.icon;
              return (
                <button
                  key={format}
                  type="button"
                  role="menuitem"
                  onClick={() => void handleDownload(format)}
                  disabled={busy !== null}
                  className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left transition-colors hover:bg-white/[0.05] disabled:opacity-50"
                >
                  <Icon className="h-3.5 w-3.5 text-accent" />
                  <span className="flex-1">
                    <span className="block text-[11px] text-ink">{meta.label}</span>
                    <span className="block font-mono text-[9px] text-zinc-600">{meta.hint}</span>
                  </span>
                  <span className="font-mono text-[9px] uppercase text-zinc-600">.{format}</span>
                </button>
              );
            })}
          </div>
          {error && (
            <div className="flex items-start gap-1.5 border-t border-alert/30 bg-alert/10 px-3 py-2 text-[10px] leading-4 text-alert">
              <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
              <span className="flex-1">{error}</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
