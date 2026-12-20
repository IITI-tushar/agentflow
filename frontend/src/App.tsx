// Three screens: Dashboard, Workflows, and one Execution's details.
import { useState } from "react";
import Dashboard from "./components/Dashboard";
import Workflows from "./components/Workflows";
import ExecutionDetail from "./components/ExecutionDetail";

type Page = "dashboard" | "workflows";

export default function App() {
  const [page, setPage] = useState<Page>("dashboard");
  const [executionId, setExecutionId] = useState<number | null>(null);

  // open an execution (from the dashboard table or after pressing Run)
  const openExecution = (id: number) => setExecutionId(id);

  return (
    <div className="app">
      <header>
        <h1>AgentFlow</h1>
        <nav>
          <button className={page === "dashboard" && !executionId ? "active" : ""}
            onClick={() => { setPage("dashboard"); setExecutionId(null); }}>Dashboard</button>
          <button className={page === "workflows" && !executionId ? "active" : ""}
            onClick={() => { setPage("workflows"); setExecutionId(null); }}>Workflows</button>
        </nav>
      </header>
      <main>
        {executionId !== null ? (
          <ExecutionDetail id={executionId} onBack={() => setExecutionId(null)} />
        ) : page === "dashboard" ? (
          <Dashboard onOpen={openExecution} />
        ) : (
          <Workflows onOpen={openExecution} />
        )}
      </main>
    </div>
  );
}
