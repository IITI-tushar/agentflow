# How to run AgentFlow

Everything here is **free**. No paid API, no paid database.

## What you need
- Python 3.10+ and Node 18+
- Redis (optional - the app still works without it)

## Option A: run on your machine (recommended)

### 1. Start Redis (optional)
```bash
redis-server            # or: sudo apt install redis-server
```
No Redis? Skip it. The app prints "Redis not available -> running in a thread instead" and works the same.

### 2. Start the backend (terminal 1)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # optional, defaults already work
uvicorn app.main:app --reload --port 8000
```
Check it: open http://localhost:8000/docs (auto-generated API page).

### 3. Start the frontend (terminal 2)
```bash
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173**

### 4. Try it
1. Click **Workflows** -> "Support Ticket Triage" -> **Run** (input is pre-filled).
2. You land on the execution page. The agent runs, then the status becomes **suspended**.
3. Click **Approve** (or **Reject**). The workflow continues (or fails).
4. Go to **Dashboard** to see status counts, latency and tokens.
5. Run "Flaky Step (retry demo)" and watch `attempts 3` (it fails twice on purpose).
6. Run Triage with `{"ticket": "How do I reset my password?"}` -> low priority, no approval.

## Option B: Docker (PostgreSQL + Redis + everything)
```bash
docker compose up --build
```
Open http://localhost:5173.
**Not tested:** Docker was not installed on the machine where this was built.

## Using a real (free) LLM
By default a **mock LLM** is used, so you need nothing. To use a real one:
1. Get a free key: https://console.groq.com (Groq) or https://aistudio.google.com (Gemini).
2. Put it in `backend/.env` (`.env.example` has the Gemini lines too):
```
LLM_API_KEY=your_key_here
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-20b
```
3. Restart the backend. Model names change over time. If you get "model not found", check the provider's model list.

Free tiers have rate limits, fine for a demo.
**Tested:** the real Groq path (`openai/gpt-oss-20b`), agent tool calls and real token counts. Never put your key in `.env.example` (it is meant to be shared). Put it in `backend/.env`, which git ignores.

## Using PostgreSQL without Docker
Set `DATABASE_URL=postgresql://user:password@localhost:5432/dbname` in `backend/.env`. Tables are created automatically.
**Not tested:** all my tests used SQLite.

## Run the tests
```bash
cd backend
source .venv/bin/activate
python -m pytest -v
```
42 tests: `tests/test_unit.py` (single functions) and `tests/test_e2e.py` (API + queue + database together). They use a temporary database and the mock LLM, never your real key. The first run downloads a ~70 MB embedding model once.

## Run the evals (needs a real LLM key in `backend/.env`)
```bash
cd backend
python -m evals.retrieval_eval      # does search find the right document? (free, local)
python -m evals.run_eval v1         # triage accuracy on 50 labelled tickets, prompt v1
python -m evals.run_eval v2         # same, prompt v2
```
Without a key, `run_eval` uses the mock LLM and prints a warning (the numbers mean nothing then).

## Troubleshooting
| Problem | Fix |
|---|---|
| `Connection refused` on port 8000 | Backend is not running (step 2) |
| Page loads but shows errors | Backend must run on port 8000 |
| Run stays `queued` | Restart the backend (the queue worker thread lives inside it) |
| Clean slate (also needed after updating, so the new example workflows are created) | Stop backend, delete `backend/agentflow.db`, start again |
