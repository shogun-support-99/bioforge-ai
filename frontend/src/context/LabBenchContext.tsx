import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export type BenchEntry = {
  name: string;
  smiles: string;
  qed?: number | null;
  mw?: number | null;
  logp?: number | null;
  sa_score?: number | null;
  pains_count?: number | null;
  brenk_count?: number | null;
  tox21?: number | null;
  herg?: number | null;
  closest_fda_drug?: string | null;
  closest_fda_tanimoto?: number | null;
  transform?: string | null;
  added_at: number;
};

export type BenchAddResult = "added" | "duplicate" | "full";

type BenchContextValue = {
  entries: BenchEntry[];
  count: number;
  addEntry: (entry: Omit<BenchEntry, "added_at"> & { added_at?: number }) => BenchAddResult;
  removeEntry: (smiles: string) => void;
  clear: () => void;
  has: (smiles: string) => boolean;
};

const STORAGE_KEY = "bioforge-lab-bench-v1";
export const BENCH_LIMIT = 5;

const LabBenchContext = createContext<BenchContextValue | null>(null);

function normalizeSmiles(value: string): string {
  return value.trim();
}

function loadEntries(): BenchEntry[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    const seen = new Set<string>();
    const clean: BenchEntry[] = [];
    for (const item of parsed) {
      if (!item || typeof item !== "object") continue;
      const smiles = normalizeSmiles(String(item.smiles ?? ""));
      const name = String(item.name ?? "").trim();
      if (!smiles || !name || seen.has(smiles)) continue;
      seen.add(smiles);
      clean.push({
        name,
        smiles,
        qed: typeof item.qed === "number" ? item.qed : null,
        mw: typeof item.mw === "number" ? item.mw : null,
        logp: typeof item.logp === "number" ? item.logp : null,
        sa_score: typeof item.sa_score === "number" ? item.sa_score : null,
        pains_count: typeof item.pains_count === "number" ? item.pains_count : null,
        brenk_count: typeof item.brenk_count === "number" ? item.brenk_count : null,
        tox21: typeof item.tox21 === "number" ? item.tox21 : null,
        herg: typeof item.herg === "number" ? item.herg : null,
        closest_fda_drug: item.closest_fda_drug ? String(item.closest_fda_drug) : null,
        closest_fda_tanimoto:
          typeof item.closest_fda_tanimoto === "number" ? item.closest_fda_tanimoto : null,
        transform: item.transform ? String(item.transform) : null,
        added_at: typeof item.added_at === "number" ? item.added_at : Date.now(),
      });
      if (clean.length >= BENCH_LIMIT) break;
    }
    return clean;
  } catch {
    return [];
  }
}

export function LabBenchProvider({ children }: { children: ReactNode }) {
  const [entries, setEntries] = useState<BenchEntry[]>(loadEntries);

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(entries));
    } catch {
      // localStorage can be unavailable in private modes; the in-memory bench still works.
    }
  }, [entries]);

  const addEntry = useCallback<BenchContextValue["addEntry"]>(
    (entry) => {
      const smiles = normalizeSmiles(String(entry.smiles ?? ""));
      if (!smiles) return "duplicate";
      if (entries.some((item) => item.smiles === smiles)) return "duplicate";
      if (entries.length >= BENCH_LIMIT) return "full";
      setEntries((current) => {
        if (current.some((item) => item.smiles === smiles)) return current;
        if (current.length >= BENCH_LIMIT) return current;
        return [
          ...current,
          {
            ...entry,
            smiles,
            name: String(entry.name || "Ligand").slice(0, 80),
            added_at: entry.added_at ?? Date.now(),
          },
        ];
      });
      return "added";
    },
    [entries]
  );

  const removeEntry = useCallback((smiles: string) => {
    setEntries((current) => current.filter((item) => item.smiles !== smiles));
  }, []);

  const clear = useCallback(() => setEntries([]), []);

  const has = useCallback(
    (smiles: string) => entries.some((item) => item.smiles === normalizeSmiles(smiles)),
    [entries]
  );

  const value = useMemo<BenchContextValue>(
    () => ({ entries, count: entries.length, addEntry, removeEntry, clear, has }),
    [entries, addEntry, removeEntry, clear, has]
  );

  return <LabBenchContext.Provider value={value}>{children}</LabBenchContext.Provider>;
}

export function useLabBench(): BenchContextValue {
  const value = useContext(LabBenchContext);
  if (!value) throw new Error("useLabBench must be used inside LabBenchProvider");
  return value;
}
