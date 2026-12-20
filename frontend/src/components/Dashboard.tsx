// Monitoring screen: totals, average latency, tokens, and recent executions.
import { api } from "../api";
import { usePolling } from "./usePolling";

export default function Dashboard({ onOpen }: { onOpen: (id: number) => void }) {
  const stats = usePolling(api.stats);
  const executions = usePolling(api.executions);
  const s = stats.data;

  return (
    <div>
      <div className="cards">
        <Card label="Total executions" value={s?.total ?? 0} />
        <Card label="Completed" value={s?.by_status.completed ?? 0} />
        <Card label="Waiting for approval" value={s?.by_status.suspended ?? 0} />
        <Card label="Failed" value={s?.by_status.failed ?? 0} />
        <Card label="Avg latency" value={`${s?.avg_duration_ms ?? 0} ms`} />
        <Card label="Total tokens" value={s?.total_tokens ?? 0} />
      </div>

      <h2>Recent executions</h2>
      {executions.error && <p className="error">{executions.error}</p>}
      <table>
        <thead>
          <tr><th>ID</th><th>Workflow</th><th>Status</th><th>Latency</th><th>Tokens</th><th>Started (UTC)</th></tr>
        </thead>
        <tbody>
          {executions.data?.map((ex) => (
            <tr key={ex.id} className="clickable" onClick={() => onOpen(ex.id)}>
              <td>#{ex.id}</td>
              <td>{ex.workflow_name}</td>
              <td><span className={`badge ${ex.status}`}>{ex.status}</span></td>
              <td>{ex.duration_ms} ms</td>
              <td>{ex.total_tokens}</td>
              <td>{ex.created_at.slice(0, 19).replace("T", " ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {executions.data?.length === 0 && <p>No executions yet. Go to Workflows and press Run.</p>}
    </div>
  );
}

function Card({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="card">
      <div className="card-value">{value}</div>
      <div className="card-label">{label}</div>
    </div>
  );
}
