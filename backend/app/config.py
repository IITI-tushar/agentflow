# All settings come from environment variables (or a .env file).
import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./agentflow.db")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")
SELF_URL = os.getenv("SELF_URL", "http://localhost:8000")
QUEUE_NAME = os.getenv("QUEUE_NAME", "agentflow:executions")

# Hosts that http_get / http_post may call. Everything else is blocked.
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")]

# search_docs: "embeddings" (meaning based) or "keywords" (word matching)
SEARCH_MODE = os.getenv("SEARCH_MODE", "embeddings")
EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
