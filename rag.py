"""RAG core: hybrid retrieval (vector + keyword) and grounded, cited generation.

CLI test:  python rag.py "How many days of maternity leave do I get?"
"""

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

import chromadb

OLLAMA_URL = os.environ.get(
    "OLLAMA_URL", "http://localhost:11434").strip().rstrip("/")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "bge-m3").strip()
CHAT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:8b")
DB_DIR = "db"
# one collection per embedding model (A/B experiments); ':latest' normalized
COLLECTION = "nepali_law_" + re.sub(r"\W+", "_",
                                    EMBED_MODEL.removesuffix(":latest"))


def _get_collection(client):
    """New per-model naming, with fallback to the legacy 'nepali_law'
    collection so pre-experiment indexes keep working."""
    try:
        return client.get_collection(COLLECTION)
    except Exception:
        return client.get_collection("nepali_law")


# Passing the system message to the LLM model in the RAG pipeline
SYSTEM = """You are a legal information assistant for Nepali law.
Answer the user's question using ONLY the provided legal sections/articles.

Rules:
- Cite every claim with the act/law name and section or article number, e.g. (Labour Act 2017, Section 45) or (Constitution of Nepal, Article 16).
- Cite ONLY section/article numbers that appear in the LEGAL SECTIONS provided below.
  Citing any section/article not present there is a serious error — before writing a
  citation, verify that exact number appears in the provided text.
- If the provided provisions do not answer the question, say clearly that the
  provided law does not cover it — NEVER invent legal provisions.
- When multiple sections/articles are provided, cite the one that actually contains
  the specific rule you are stating, not a neighbouring section.
- Answer in the same language as the question (English or Nepali).
- Be precise with numbers (days, percentages, amounts) — quote them exactly.
- End with: "This is legal information, not legal advice."
"""


def _post(path, payload, timeout=300):
    req = urllib.request.Request(
        f"{OLLAMA_URL}{path}", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


# ---------- query preprocessing (Phase 2 tuning) ----------

DEVANAGARI_RE = re.compile(r"[ऀ-ॿ]")


def _llm_short(prompt: str) -> str:
    """One short, fast LLM call (no thinking, capped output)."""
    try:
        resp = _post("/api/chat", {
            "model": CHAT_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False, "think": False, "keep_alive": "30m",
            "options": {"num_predict": 120},
        }, timeout=60)
        return resp["message"].get("content", "").strip()
    except Exception:
        return ""


def translate_if_nepali(query: str) -> str:
    if os.environ.get("TRANSLATE_QUERY") != "1":
        return query
    if not DEVANAGARI_RE.search(query):
        return query
    t = _llm_short(
        "Translate this Nepali question to English. It is about labour law and constitutional rights. "
        f"Reply with ONLY the English translation, nothing else.\n\n{query}")
    return t if t else query


def legal_expand(query: str) -> str:
    t = _llm_short(
        "Rewrite this question using formal legal terminology (words like remuneration, deduction, leave, "
        "fundamental rights, citizenship). Keep it one sentence. Reply with ONLY the rewritten "
        f"question.\n\n{query}")
    return t if t else query


def _keyword_score(query: str, text: str, title: str) -> float:
    words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 2]
    if not words:
        return 0.0
    t, ttl = text.lower(), title.lower()
    score = sum(1.0 for w in words if w in t) + \
        sum(2.0 for w in words if w in ttl)
    return score / (len(words) * 3)


def get_sec_num(meta: dict) -> str:
    """Helper function to safely extract Section or Article identifier."""
    return str(meta.get("section_or_article") or meta.get("section") or "")


def retrieve(query: str, k: int = 5) -> list[dict]:
    """Hybrid retrieval: vector search widened, re-scored with keyword overlap."""
    client = chromadb.PersistentClient(path=DB_DIR)
    col = _get_collection(client)

    q_en = translate_if_nepali(query)
    queries = [q_en]
    if os.environ.get("EXPAND_QUERY") == "1":
        expanded = legal_expand(q_en)
        if expanded and expanded.lower() != q_en.lower():
            queries.append(expanded)

    vecs = _post("/api/embed", {"model": EMBED_MODEL, "input": queries},
                 timeout=60)["embeddings"]
    best = {}  # chunk id -> scored entry
    for q, qvec in zip(queries, vecs):
        res = col.query(query_embeddings=[qvec], n_results=min(k * 3, 30),
                        include=["documents", "metadatas", "distances"])
        for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0],
                                        res["metadatas"][0],
                                        res["distances"][0]):
            vec_score = 1 - dist                   # cosine similarity
            kw = _keyword_score(q, doc, meta.get("title", ""))
            score = 0.7 * vec_score + 0.3 * kw
            if cid not in best or score > best[cid]["score"]:
                best[cid] = {"text": doc, "meta": meta, "score": score}
    scored = sorted(best.values(), key=lambda x: -x["score"])

    # Dedupe by section/article number using the get_sec_num helper
    seen, out = set(), []
    for s in scored:
        sec = get_sec_num(s["meta"])
        if sec not in seen:
            seen.add(sec)
            out.append(s)
        if len(out) == k:
            break
    return out


def answer(query: str, k: int = 5) -> dict:
    hits = retrieve(query, k)

    context_blocks = []
    for h in hits:
        sec_str = get_sec_num(h["meta"])
        label = "Article" if "constitution" in h["meta"].get(
            "act", "").lower() else "Section"
        context_blocks.append(
            f"[{h['meta'].get('act', '')}, {label} {sec_str} "
            f"({h['meta'].get('title', '')})]\n{h['text']}"
        )
    context = "\n\n---\n\n".join(context_blocks)

    resp = _post("/api/chat", {
        "model": CHAT_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"LEGAL SECTIONS:\n{context}\n\n"
             f"QUESTION: {query}"},
        ],
        "stream": False, "think": False, "keep_alive": "30m",
        "options": {"num_ctx": 8192},
    })
    text = resp["message"].get("content", "").strip()
    return {"answer": text,
            "sources": [{"section": get_sec_num(h["meta"]),
                         "title": h["meta"].get("title", ""),
                         "act": h["meta"].get("act", ""),
                         "score": round(h["score"], 3)} for h in hits]}


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "How many days of maternity leave do I get?"
    result = answer(q)
    print(result["answer"])
    print("\nSources:", [(s["section"], s["title"])
          for s in result["sources"]])
