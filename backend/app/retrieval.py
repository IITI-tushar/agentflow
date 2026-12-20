# Finds the lines in docs_data/ that best match a question.
# Two ways: keywords (count shared words) and embeddings (match by meaning).
# evals/retrieval_eval.py measures both.
from pathlib import Path
import numpy as np
from app import config

DOCS_DIR = (Path(__file__).resolve().parent.parent / "docs_data").resolve()

_model = None
_cache = {}  # chunks and their vectors, built on first search


def load_chunks():
    """One chunk = one line of a text file. Returns [(filename, line), ...]."""
    chunks = []
    for file in sorted(DOCS_DIR.glob("*.txt")):
        for line in file.read_text().splitlines():
            if len(line.strip()) > 20:  # skip the title lines
                chunks.append((file.name, line.strip()))
    return chunks


def embed(texts):
    global _model
    if _model is None:
        from fastembed import TextEmbedding
        _model = TextEmbedding(config.EMBED_MODEL)
    vectors = np.array(list(_model.embed(texts)))
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)  # length 1


def search_embeddings(query, k=3):
    if "vectors" not in _cache:
        _cache["chunks"] = load_chunks()
        _cache["vectors"] = embed([line for _, line in _cache["chunks"]])
    scores = _cache["vectors"] @ embed([query])[0]  # cosine similarity
    best = np.argsort(-scores)[:k]
    return [(float(scores[i]), *_cache["chunks"][i]) for i in best]


def search_keywords(query, k=3):
    words = [w.lower().strip(",.?!") for w in query.split() if len(w) > 3]
    hits = []
    for filename, line in load_chunks():
        score = sum(1 for w in words if w in line.lower())
        if score:
            hits.append((float(score), filename, line))
    hits.sort(key=lambda h: -h[0])
    return hits[:k]


def search(query, k=3):
    if config.SEARCH_MODE == "keywords":
        return search_keywords(query, k)
    return search_embeddings(query, k)
