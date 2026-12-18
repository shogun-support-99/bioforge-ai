import { useEffect, useState } from "react";

export type AgentContextPayload = {
  route: string;
  active_smiles?: string;
  active_metrics?: Record<string, number>;
  active_target?: string;
  active_drugs?: string[];
  active_name?: string;
  active_drug?: string;
};

let current: AgentContextPayload = { route: "/" };
const listeners = new Set<(value: AgentContextPayload) => void>();

export function publishAgentContext(next: AgentContextPayload) {
  current = { ...next };
  listeners.forEach((listener) => listener(current));
}

/** Publish the live page state that BioAgent should resolve pronouns against. */
export function usePublishAgentContext(value: AgentContextPayload, deps: unknown[]) {
  useEffect(() => {
    publishAgentContext(value);
    return () => {
      publishAgentContext({ route: window.location.pathname });
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}

export function useAgentContext(): AgentContextPayload {
  const [value, setValue] = useState<AgentContextPayload>(current);
  useEffect(() => {
    listeners.add(setValue);
    setValue(current);
    return () => {
      listeners.delete(setValue);
    };
  }, []);
  return value;
}

export function cleanMetrics(input: Record<string, number | null | undefined>): Record<string, number> {
  const out: Record<string, number> = {};
  Object.entries(input).forEach(([key, value]) => {
    if (typeof value === "number" && Number.isFinite(value)) out[key] = value;
  });
  return out;
}
