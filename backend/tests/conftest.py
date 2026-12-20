# Runs before any test file is imported.
# Tests must never use the real database, the real queue or the real LLM.
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["QUEUE_NAME"] = "agentflow:test_queue"
os.environ["LLM_API_KEY"] = ""          # empty = mock LLM
os.environ["SEARCH_MODE"] = "keywords"  # fast, no model download (embeddings have their own test)
