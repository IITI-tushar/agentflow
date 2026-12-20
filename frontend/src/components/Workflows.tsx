// List workflows, run them with JSON input, or create a new one from JSON.
import { useState } from "react";
import { api } from "../api";
import { usePolling } from "./usePolling";
import { Workflow } from "../types";

// example inputs so the Run button works right away
const SAMPLE_INPUT: Record<string, string> = {
  Triage: '{"ticket": "Checkout page is down, urgent!"}',
  Summarizer: '{"filename": "refund_policy.txt"}',
};

function defaultInput(name: string) {
  const key = Object.keys(SAMPLE_INPUT).find((k) => name.includes(k));
  return key ? SAMPLE_INPUT[key] : "{}";
}

export default function Workflows({ onOpen }: { onOpen: (id: number) => void }) {
  const [reload, setReload] = useState(0);
  const workflows = usePolling(api.workflows, [reload]);
  const [newName, setNewName] = useState("");
  const [newJson, setNewJson] = useState("");
  const [message, setMessage] = useState("");

  async function create() {
    try {
      await api.createWorkflow(newName, JSON.parse(newJson));
      setMessage("Workflow created!");
      setNewName(""); setNewJson("");
      setReload(reload + 1);
    } catch (e) {
      setMessage("Error: " + e);
    }
  }

  return (
    <div>
      <h2>Workflows</h2>
      {workflows.data?.map((w) => <WorkflowCard key={w.id} workflow={w} onOpen={onOpen} />)}

      <h2>Create a workflow</h2>
      <input placeholder="Name" value={newName} onChange={(e) => setNewName(e.target.value)} />
      <textarea rows={8} placeholder='{"nodes": [...], "edges": [...]}' value={newJson}
        onChange={(e) => setNewJson(e.target.value)} />
      <button onClick={create}>Create</button>
      {message && <p>{message}</p>}
    </div>
  );
}

function WorkflowCard({ workflow, onOpen }: { workflow: Workflow; onOpen: (id: number) => void }) {
  const [input, setInput] = useState(defaultInput(workflow.name));
  const [showDef, setShowDef] = useState(false);
  const [error, setError] = useState("");

  async function run() {
    try {
      const ex = await api.run(workflow.id, JSON.parse(input));
      onOpen(ex.id);
    } catch (e) {
      setError("Error: " + e);
    }
  }

  return (
    <div className="panel">
      <b>{workflow.name}</b>
      <label>Input (JSON)</label>
      <textarea rows={2} value={input} onChange={(e) => setInput(e.target.value)} />
      <button onClick={run}>Run</button>{" "}
      <button className="secondary" onClick={() => setShowDef(!showDef)}>
        {showDef ? "Hide" : "Show"} definition
      </button>
      {error && <p className="error">{error}</p>}
      {showDef && <pre>{JSON.stringify(workflow.definition, null, 2)}</pre>}
    </div>
  );
}
