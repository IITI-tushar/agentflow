# Writing a workflow

A workflow is JSON with two lists: `nodes` and `edges`.

```json
{
  "nodes": [
    {"id": "start",  "type": "trigger"},
    {"id": "triage", "type": "agent", "config": {
        "system": "You are a support triage assistant. Reply with JSON only.",
        "prompt": "Ticket: {{input.ticket}}",
        "schema": "triage",
        "tools": ["search_docs"]}},
    {"id": "check",  "type": "condition", "config": {
        "left": "{{triage.priority}}", "operator": "equals", "right": "HIGH"}},
    {"id": "ok",     "type": "approval", "config": {"message": "Escalate?"}},
    {"id": "notify", "type": "action", "config": {"kind": "log", "message": "done"}}
  ],
  "edges": [
    {"source": "start",  "target": "triage"},
    {"source": "triage", "target": "check"},
    {"source": "check",  "target": "ok", "branch": "true"},
    {"source": "ok",     "target": "notify"}
  ]
}
```

## Rules
- Every node has a unique `id` and a `type`. Every edge points at real node ids.
- Cycles are rejected. Unknown node types are rejected. You get a clear error list when you save.
- `{{node_id.field}}` inserts a value from an earlier node's output. `{{input.x}}` inserts a value from the run input.
- An edge leaving a condition has `"branch": "true"` or `"branch": "false"`.
- Any node may set `retries` (default 2, but 0 for actions) and `retry_delay` (seconds).

## Node types

| Type | Config | Output |
|---|---|---|
| `trigger` | none | the run input |
| `condition` | `left`, `operator` (`equals`, `not_equals`, `contains`, `gt`, `lt`), `right` | `result` (true/false) |
| `agent` | `prompt`, `system`, `tools` (list), `schema` (optional) | `output` (text), `tokens`, plus the schema fields |
| `action` | `kind`: `log` (`message`) or `http_post` (`url`, `body`) | `message`, or `status_code` and `response` |
| `approval` | `message` | pauses until a person approves or rejects |

`schema: "triage"` makes the agent answer `{"priority": "HIGH" or "LOW", "reason": "..."}`. Bad JSON counts as a failure and is retried. Then `{{triage.priority}}` works in later nodes.

## Agent tools

| Tool | Use |
|---|---|
| `read_document` | read a file from `backend/docs_data/` |
| `search_docs` | find the documents that best match a question |
| `http_get` | GET a URL (only hosts in `ALLOWED_HOSTS`) |

## Example workflows (created on first start)
1. **Support Ticket Triage**: agent decides priority, HIGH waits for approval then posts to `/api/echo`, LOW logs an auto-reply.
2. **Document Summarizer**: agent reads a document and summarizes it.
3. **Flaky Step**: fails twice on purpose to show retries (`attempts 3`).

## Try it from the command line
```bash
curl -X POST localhost:8000/api/workflows/1/run -H 'content-type: application/json' \
     -d '{"input": {"ticket": "Checkout page is down for everyone"}}'
curl localhost:8000/api/executions/1
curl -X POST localhost:8000/api/executions/1/approval -H 'content-type: application/json' -d '{"approved": true}'
```
Full API list: http://localhost:8000/docs
