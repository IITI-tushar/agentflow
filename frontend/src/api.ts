// One small helper for every backend call
import { Execution, Stats, Workflow } from "./types";

async function call<T>(url: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(JSON.stringify((await res.json()).detail));
  return res.json();
}

export const api = {
  stats: () => call<Stats>("/api/stats"),
  workflows: () => call<Workflow[]>("/api/workflows"),
  createWorkflow: (name: string, definition: unknown) =>
    call<Workflow>("/api/workflows", "POST", { name, definition }),
  run: (id: number, input: unknown) =>
    call<Execution>(`/api/workflows/${id}/run`, "POST", { input }),
  executions: () => call<Execution[]>("/api/executions"),
  execution: (id: number) => call<Execution>(`/api/executions/${id}`),
  approve: (id: number, approved: boolean) =>
    call<Execution>(`/api/executions/${id}/approval`, "POST", { approved }),
};
