// Shapes of the JSON the backend sends us
export type Workflow = {
  id: number;
  name: string;
  definition: unknown;
};

export type Execution = {
  id: number;
  workflow_id: number;
  workflow_name: string;
  status: string;
  input: Record<string, unknown>;
  error: string | null;
  total_tokens: number;
  duration_ms: number;
  created_at: string;
  nodes?: NodeRun[];
};

export type NodeRun = {
  node_id: string;
  node_type: string;
  status: string;
  output: Record<string, unknown>;
  logs: string[];
  error: string | null;
  attempts: number;
  tokens: number;
  duration_ms: number;
};

export type Stats = {
  total: number;
  by_status: Record<string, number>;
  avg_duration_ms: number;
  total_tokens: number;
};
