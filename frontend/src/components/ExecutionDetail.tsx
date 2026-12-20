// One execution: status, per-node logs/latency/tokens, and Approve / Reject buttons.
import { api } from "../api";
import { usePolling } from "./usePolling";

export default function ExecutionDetail({ id, onBack }: { id: number; onBack: () => void }) {
  const { data: ex, error } = usePolling(() => api.execution(id), [id]);

  if (error) return <p className="error">{error}</p>;
  if (!ex) return <p>Loading...</p>;

  return (
    <div>
      <button className="secondary" onClick={onBack}>&larr; Back</button>
      <h2>
        Execution #{ex.id} <span className={`badge ${ex.status}`}>{ex.status}</span>
      </h2>
      <p>
        {ex.workflow_name} | latency {ex.duration_ms} ms | tokens {ex.total_tokens}
      </p>
      <p>Input: <code>{JSON.stringify(ex.input)}</code></p>
      {ex.error && <p className="error">Error: {ex.error}</p>}

      {ex.nodes?.map((n) => (
        <div className="panel" key={n.node_id}>
          <b>{n.node_id}</b> <small>({n.node_type})</small>{" "}
          <span className={`badge ${n.status}`}>{n.status}</span>
          <div className="meta">
            attempts {n.attempts} | {n.duration_ms} ms | tokens {n.tokens}
          </div>

          {n.status === "waiting_approval" && (
            <div>
              <button onClick={() => api.approve(ex.id, true)}>Approve</button>{" "}
              <button className="danger" onClick={() => api.approve(ex.id, false)}>Reject</button>
            </div>
          )}

          {n.logs.length > 0 && <pre className="logs">{n.logs.join("\n")}</pre>}
          {n.error && <p className="error">{n.error}</p>}
          {Object.keys(n.output).length > 0 && <pre>{JSON.stringify(n.output, null, 2)}</pre>}
        </div>
      ))}
    </div>
  );
}
