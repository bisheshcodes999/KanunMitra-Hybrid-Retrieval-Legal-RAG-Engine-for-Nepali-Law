"""Build the vector index: chunks.json -> ChromaDB with local Ollama embeddings.

Usage: python index.py            (after running ingest.py)
"""

import json
import os
import urllib.request
from pathlib import Path

import chromadb
import re as _re

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434").strip().rstrip("/")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "bge-m3").strip()
DB_DIR = "db"
# one collection per embedding model, so A/B experiments can coexist
COLLECTION = "nepali_law_" + _re.sub(r"\W+", "_", EMBED_MODEL.removesuffix(":latest"))


def embed(texts: list[str]) -> list[list[float]]:
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/embed",
        data=json.dumps({"model": EMBED_MODEL, "input": texts}).encode(),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["embeddings"]


def main():
    chunks_path = Path("data/chunks.json")
    if not chunks_path.exists():
        raise SystemExit("Error: 'data/chunks.json' not found. Please run ingest.py first.")

    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    client = chromadb.PersistentClient(path=DB_DIR)
    
    # Re-create collection for a clean index run
    try:
        client.delete_collection(COLLECTION)
    except Exception:
        pass
    col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})

    B = 32
    for i in range(0, len(chunks), B):
        batch = chunks[i:i + B]
        
        # Embed title together with text — titles carry strong signal
        vecs = embed([f"{c.get('title', '')}\n{c.get('text', '')}" for c in batch])
        
        # Build flexible metadata list using .get() to support Acts & Constitution
        metadatas = [
            {
                "act": c.get("act", ""),
                "content_type": c.get("content_type", "prose"),
                "chapter_or_part": str(c.get("chapter_or_part") or c.get("chapter") or ""),
                "section_or_article": str(c.get("section_or_article") or c.get("section") or ""),
                "page": str(c.get("page") or ""),
                "title": c.get("title", ""),
            }
            for c in batch
        ]

        col.add(
            ids=[c["id"] for c in batch],
            embeddings=vecs,
            documents=[c["text"] for c in batch],
            metadatas=metadatas,
        )
        print(f"indexed {min(i + B, len(chunks))}/{len(chunks)}")
        
    print(f"Done — collection '{COLLECTION}' successfully saved in ./{DB_DIR}")


if __name__ == "__main__":
    main()