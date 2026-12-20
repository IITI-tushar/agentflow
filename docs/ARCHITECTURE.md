# Architecture

How AgentFlow works, from a click on **Run** to a finished execution.

## The big picture

```
 React UI  --HTTP-->  FastAPI (main.py)  --push id-->  Redis list  --pop-->  Worker thread
                          |                                                     |
                          |                                              Engine (engine.py)
                          v                                                     |
                     Database  <------ saves every node's result ---------------+
              (SQLite or PostgreSQL)                                            |
                                                          runs one node at a time:
                                          trigger | condition | agent | action | approval
                                                                          |
                                                              Agent (agent.py, LangGraph)
                                                                          |
                                                          LLM (llm.py)  +  Tools (tools.py)
```

If Redis is not running, the API starts a plain thread instead. Everything else is the same.

## What happens when you click Run

1. `POST /api/workflows/{id}/run` creates an **Execution** row (status `queued`) and pushes its id to the queue.
2. The worker pops the id. The engine **claims** it with one atomic update (`queued -> running`). If a duplicate message arrives, the claim fails and the job is skipped.
3. The engine loops over the nodes. A node runs when **all its parent nodes are finished**. A node is **skipped** if none of its incoming edges is active (for example, the other side of a condition).
4. After every node, its status, output, logs, attempts, tokens and time are saved in the `node_runs` table. Nothing lives only in memory.
5. An **approval** node pauses: node = `waiting_approval`, execution = `suspended`. The worker moves on.
6. `POST /api/executions/{id}/approval` claims the approval atomically (a second click gets HTTP 409), then queues the execution again. The engine reloads the saved rows and continues with the nodes still `pending`. Rejecting fails the execution.
7. When all nodes are done, the execution is `completed` and its total tokens and duration are stored.

## Database (3 tables)

| Table | One row per | Key columns |
|---|---|---|
| `workflows` | workflow | `name`, `definition` (JSON: nodes + edges) |
| `executions` | run | `status`, `input`, `error`, `total_tokens`, `duration_ms` |
| `node_runs` | node in a run | `node_id`, `node_type`, `status`, `output`, `logs`, `attempts`, `tokens`, `duration_ms` |

Statuses: execution = `queued | running | suspended | completed | failed`. Node = `pending | running | waiting_approval | completed | failed | skipped`.

## Failure handling

| Problem | What happens |
|---|---|
| A node raises an error | Retried up to `retries` times (waits `retry_delay` seconds). Then the execution is `failed`. |
| Action nodes (`http_post`) | **0 retries by default**, so a retry cannot post twice by accident. |
| A 4xx answer from an API, or a blocked URL | `NoRetry`: fails at once, because retrying cannot help. |
| The AI answers with bad JSON | The schema check raises an error, so the node retries. |
| Server crashes mid-run | On startup, `running` executions become `failed` and `queued` ones are queued again. |
| LLM is slow or down | 60 s timeout, a few automatic retries. |

## The agent node

`agent.py` is a small LangGraph graph: `llm -> (wants a tool?) -> tools -> llm ... -> END`, with a step limit.
- The agent may only use the tools listed on its node. Anything else returns an error message to the AI.
- Tool errors become messages the AI can read, not crashes.
- `llm.py` picks the model: a Google Gemini client, an OpenAI-style client (Groq etc.), or a **mock LLM** when there is no API key (offline, free, used in tests).

**Tools** (`tools.py`): `read_document` (a file in `docs_data/`), `search_docs` (finds the best matching documents by meaning using embeddings, or by keywords), `http_get` (only hosts in `ALLOWED_HOSTS`).

## Safety

- `security.py` blocks any URL whose host is not in `ALLOWED_HOSTS` (stops the AI or a workflow from calling internal addresses).
- Prompt v2 tells the AI that ticket text is untrusted data. The condition node reads a **parsed field** (`{{triage.priority}} equals HIGH`), not free text.
- Secrets live in `backend/.env`, which git ignores.

## Folder map

```
backend/app/
  main.py        API routes
  engine.py      the runtime: scheduling, state, retries, approval   <- most important file
  nodes.py       what each node type does + {{template}} filling
  agent.py       LangGraph agent loop
  tools.py       tools the agent can call
  retrieval.py   document search (embeddings + keyword baseline)
  llm.py         real or mock LLM
  prompts.py     triage prompts v1 and v2
  schemas.py     checks the AI's JSON answer
  security.py    URL allowlist
  queue.py       Redis queue + worker
  models.py      the 3 tables
  seed.py        3 example workflows
backend/docs_data/   documents the agent can search and read
backend/evals/       accuracy tests for the AI
backend/tests/       pytest tests
frontend/src/        React + TypeScript UI (Workflows, Executions, Dashboard)
```

## Known limits

Nodes run one at a time (no parallel branches). No login. Docker and PostgreSQL are set up but untested. The worker runs inside the API process. See [../decisions.md](../decisions.md) for why each choice was made.
