# Reusable tools the AI agent can call.
# Every tool takes ONE string input and returns a string. Easy to add more.
import httpx
from langchain_core.tools import tool
from app.errors import NoRetry
from app.retrieval import DOCS_DIR, search
from app.security import check_url


@tool
def read_document(filename: str) -> str:
    """Read a text document from the docs folder, e.g. refund_policy.txt"""
    path = (DOCS_DIR / filename).resolve()
    if DOCS_DIR not in path.parents:  # block things like ../../secret
        return "Error: not allowed"
    if not path.exists():
        return f"Error: file {filename} not found"
    return path.read_text()[:3000]


@tool
def search_docs(query: str) -> str:
    """Search all documents. Returns the best matching lines (by meaning)."""
    hits = search(query, k=3)
    return "\n".join(f"{filename}: {line}" for _, filename, line in hits) or "No matches found"


@tool
def http_get(url: str) -> str:
    """Call an external API with a GET request and return the first 1000 characters."""
    if not url.startswith(("http://", "https://")):
        return "Error: url must start with http:// or https://"
    try:
        check_url(url)
    except NoRetry as e:
        return f"Error: {e}"
    response = httpx.get(url, timeout=10)  # redirects are not followed
    return response.text[:1000]


# Registry: workflow JSON refers to tools by name
TOOLS = {t.name: t for t in [read_document, search_docs, http_get]}
