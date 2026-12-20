# Decisions (and why)

Short answers to "why did you build it this way?". Good for interviews.

## 1. Workflows are JSON, not a drag-and-drop editor
A workflow is `{"nodes": [...], "edges": [...]}`. The UI lets you paste JSON, run it and watch it. A visual graph editor would add days of work and teach nothing about the engine. **Trade-off:** less pretty. The engine is the same either way.

## 2. SQLAlchemy + SQLite by default, PostgreSQL by changing one env var
SQLite is free and needs no install. SQLAlchemy lets the same code run on PostgreSQL (`DATABASE_URL`). `docker-compose.yml` starts Postgres. **Honest note:** I only tested SQLite.

## 3. Redis as a job queue
The API does not run workflows itself. It saves an `Execution` row and pushes its id to a Redis list (`RPUSH`). A worker thread pops it (`BLPOP`) and runs the engine. This keeps API calls fast and is how real systems do it. **Fallback:** if Redis is down we run the job in a plain thread, so the app still works. **Trade-off:** the worker lives inside the API process. In production you would run it as its own process.

## 4. A custom engine (not LangGraph or Temporal) runs the workflow
**Honest reason: I built it to learn how a workflow runtime works** (scheduling, saved state, retries, pausing). It is ~200 lines of plain Python in `engine.py`.
**What I would use in production:** Temporal (durable execution) or LangGraph's checkpointer + interrupts for the human-approval pause. Those are tested by thousands of users; mine is not.
LangGraph is used only **inside the agent node** (see next).

## 5. LangGraph for the agent node
The agent is a tiny graph: `llm -> (tool call?) -> tools -> llm ... -> END`. That is the standard agent loop, and LangGraph draws it clearly. I wrote the graph by hand (not the prebuilt `create_react_agent`) so you can see every step.

## 6. State = rows in the database
After every node we commit its status, output, logs, attempts, tokens and time to the `node_runs` table. That is the "state persistence". It also makes pause/resume easy: to resume, the engine simply reloads the rows and continues with nodes that are still `pending`. Nothing is kept only in memory.

## 7. Human-in-the-loop = suspend, then re-queue
Approval node -> status `waiting_approval`, execution -> `suspended`, the worker moves on and forgets it. `POST /approval` marks the node done and pushes the execution to the queue again. Rejecting fails the execution. Time spent waiting for a human is **not** counted in latency.

## 8. Dependency-aware scheduling (sequential)
A node runs only when **all** its parents are finished. A node is **skipped** if none of its incoming edges is active (e.g. the other side of a condition). Nodes run one at a time. **Trade-off:** no parallel branches. Next step would be a thread pool for nodes that are ready at the same time.

## 9. Retries
Agent and condition nodes retry on any exception: default 2 retries (3 attempts), 1 second apart. **Action nodes default to 0 retries** because a repeated POST can have a side effect twice; a workflow can opt in with `retries`. Errors that cannot be fixed by trying again (`NoRetry`: 4xx answers, blocked hosts) stop at once. After the last failure the execution is `failed` and the remaining nodes are `skipped`. No exponential backoff (kept simple).

## 10. Free LLM through one OpenAI-compatible client
Groq, Gemini and Ollama all speak the "OpenAI API format". One `ChatOpenAI(base_url=..., api_key=...)` works for all, so switching provider is 3 env vars. **No key -> a mock LLM** that calls its first tool and gives a canned answer. This makes the app and tests free, offline and deterministic. Tested with Groq (`openai/gpt-oss-20b`). Groq retires model names now and then, so check their list if you get a 404.

## 11. Tools take one string, and search uses embeddings
`read_document`, `search_docs`, `http_get`: each takes one string and returns a string. Adding a tool = one decorated function + one line in `TOOLS`.
`search_docs` first used word matching. It now embeds every line of `docs_data/` with a small local model (`bge-small-en-v1.5` via `fastembed`, no GPU, no API key) and returns the 3 closest lines. The vectors sit in a plain numpy array in memory (6 files, ~25 lines), so no vector database is needed. **Measured** with `python -m evals.retrieval_eval` (numbers in README). **Limit:** one line = one chunk, fine for these short docs, not for long documents.

## 12. Polling instead of WebSockets
The React pages re-fetch every 2 seconds. Easy to read, good enough for a dashboard.

## 13. The AI must answer in JSON, and we check it
The triage agent used to end with `PRIORITY: HIGH` and a condition searched the text for it. That breaks when the AI (or the ticket) writes that phrase anywhere. Now the agent node has `"schema": "triage"`: the answer must be JSON like `{"priority": "HIGH", "reason": "..."}`, checked with Pydantic (`schemas.py`). Invalid answer = node error = normal retry. The condition compares `{{triage.priority}}` to `HIGH`.

## 14. Evals decide prompt changes
`backend/evals/tickets.csv` has 50 labelled tickets (normal, tricky, and prompt-injection ones). `python -m evals.run_eval v1|v2` runs the agent on all of them and prints accuracy and the mistakes. Prompt v2 was written after reading v1's mistakes. Labels follow `docs_data/support_policy.txt`, and I wrote both the labels and the tickets (so this is a small, self-made test set, not real customer data).

## 15. Safety rules
- `http_get` / `http_post` can only call hosts in `ALLOWED_HOSTS` (plus this server). Blocks things like the cloud metadata address `169.254.169.254`. Redirects are not followed.
- An agent can only use the tools its node lists. A made-up tool name returns an error to the AI instead of running.
- The prompt tells the AI the ticket is untrusted data. The eval set has 8 injection tickets to check this.

## 16. Reliability rules
- **Claim before run:** `queued -> running` is one atomic `UPDATE`. If the same job arrives twice, the second does nothing.
- **Claim before approve:** `suspended -> queued` is also one `UPDATE`, so a double click resumes only once (the second gets 409).
- **Startup recovery:** on start, executions still `running` are marked `failed` (we do not know which side effects already happened), and `queued` ones are put back on the queue.
- **Actions are not retried by default** (a retried POST can run twice). Agent/other nodes retry 2 times. A 4xx answer or a blocked URL is never retried.

## 17. Known limits
- Nodes run one at a time (no parallel branches).
- No login. Anyone who can reach the API can run workflows. Do not expose it publicly as is.
- Only host names are checked, not what a name resolves to (DNS tricks are not covered).
- A job is removed from Redis before it runs. A crash loses the Redis message, but startup recovery handles the execution row.
- Worker runs inside the API process (one thread). A slow node blocks the next job.
- CORS allows every origin.
- Postgres and Docker setups exist but are not tested yet.
