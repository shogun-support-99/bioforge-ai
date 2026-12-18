import { useEffect, useState } from "react";
import { Check, Copy, Cpu, Database, Fingerprint, Loader2, RefreshCw, ShieldCheck, X } from "lucide-react";
import { api, type ReceiptResponse, type ShowcaseStory } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

type Props = {
  open: boolean;
  onClose: () => void;
  story?: ShowcaseStory | null;
  dataset?: string;
  payload?: Record<string, unknown>;
  title?: string;
};

export function VerifySourceDrawer({ open, onClose, story, dataset, payload, title }: Props) {
  const [receipt, setReceipt] = useState<ReceiptResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const activeDataset = story?.dataset ?? dataset ?? "BioForge AI dataset";
  const activePayload = story?.payload ?? payload ?? { dataset: activeDataset };

  async function load() {
    setBusy(true);
    setError(null);
    try {
      const value = await api.systemReceipt({ dataset: activeDataset, payload: activePayload });
      setReceipt(value);
    } catch (err) {
      setError(err instanceof Error ? err.message : "receipt unavailable");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!open) return;
    setReceipt(null);
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, activeDataset]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const hash = receipt?.receipt.hash ?? story?.receipt?.hash ?? "computing…";
  const engine = receipt?.compute_engine ?? story?.compute_engine ?? "…";
  const ms = receipt?.compute_ms ?? story?.compute_ms;

  return (
    <div className="fixed inset-0 z-[150]">
      <button type="button" aria-label="Close verify source" onClick={onClose} className="absolute inset-0 bg-ink/40 backdrop-blur-[2px]" />
      <aside
        data-testid="verify-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Verify source and provenance"
        className="absolute inset-y-0 right-0 flex w-[min(94vw,440px)] flex-col border-l border-hairline bg-panel shadow-panel"
      >
        <header className="flex items-start justify-between gap-3 border-b border-hairline px-5 py-4">
          <div>
            <div className="eyebrow flex items-center gap-2"><ShieldCheck className="h-3.5 w-3.5 text-accent-strong" /> Receipts first</div>
            <h2 className="mt-1 text-base font-semibold tracking-tight">{title ?? "Verify source"}</h2>
            <p className="mt-1 text-[11px] leading-5 text-muted">Every metric resolves to a dataset, a compute engine and a reproducible SHA-256 receipt.</p>
          </div>
          <button type="button" aria-label="Close verify source" onClick={onClose} className="grid h-8 w-8 shrink-0 place-items-center rounded-md border border-hairline text-muted hover:text-ink">
            <X className="h-3.5 w-3.5" />
          </button>
        </header>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4">
          <div className="rounded-lg border border-hairline bg-canvas/50 p-3">
            <div className="flex items-center gap-2 text-[9px] font-semibold uppercase tracking-[0.1em] text-muted"><Database className="h-3 w-3" /> Dataset</div>
            <div data-testid="verify-dataset" className="mt-1.5 text-[11px] font-medium leading-5 text-ink">{activeDataset}</div>
          </div>

          <div className="rounded-lg border border-hairline bg-canvas/50 p-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-[9px] font-semibold uppercase tracking-[0.1em] text-muted"><Fingerprint className="h-3 w-3" /> SHA-256 receipt</div>
              <button
                type="button"
                onClick={() => {
                  void navigator.clipboard?.writeText(hash).then(() => {
                    setCopied(true);
                    window.setTimeout(() => setCopied(false), 1400);
                  });
                }}
                className="inline-flex items-center gap-1 text-[9px] text-muted hover:text-ink"
              >
                {copied ? <Check className="h-3 w-3 text-safe" /> : <Copy className="h-3 w-3" />} {copied ? "Copied" : "Copy"}
              </button>
            </div>
            <div data-testid="verify-hash" className="mt-2 break-all font-mono text-[10px] leading-5 text-ink">{hash}</div>
            <div className="mt-1.5 font-mono text-[9px] text-muted">
              {receipt ? "sha256 · " + receipt.receipt.bytes + " canonical bytes" : "hashing canonical JSON payload"}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div className="rounded-lg border border-hairline bg-canvas/50 p-3">
              <div className="flex items-center gap-1.5 text-[9px] font-semibold uppercase tracking-[0.1em] text-muted"><Cpu className="h-3 w-3" /> Engine</div>
              <div data-testid="verify-engine" className="mt-1.5 font-mono text-[11px] font-semibold text-ink">{engine}</div>
            </div>
            <div className="rounded-lg border border-hairline bg-canvas/50 p-3">
              <div className="text-[9px] font-semibold uppercase tracking-[0.1em] text-muted">Live latency</div>
              <div data-testid="verify-ms" className="mt-1.5 font-mono text-[11px] font-semibold text-ink">{ms == null ? "…" : ms.toFixed(3) + " ms"}</div>
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5">
            <Badge tone={engine === "rust-pyo3" ? "safe" : "amber"}>{engine === "rust-pyo3" ? "Rust · PyO3" : "Python fallback"}</Badge>
            <Badge tone={story?.badge === "cached" ? "amber" : "accent"}>{story?.badge === "cached" ? "Cached showcase" : "Always-live"}</Badge>
            <Badge tone="neutral">reproducible input hash</Badge>
          </div>

          {error ? <p className="rounded-lg border border-amber/30 bg-amber/10 px-3 py-2 text-[10px] leading-5 text-amber">{error}</p> : null}

          <Button type="button" variant="secondary" size="sm" onClick={() => void load()} disabled={busy} className="w-full">
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />} Recompute receipt
          </Button>

          <p className="text-[9px] leading-5 text-muted">
            The receipt is the SHA-256 digest of the canonical JSON dataset payload. Re-running the same inputs on the same engine reproduces the hash.
          </p>
        </div>
      </aside>
    </div>
  );
}
