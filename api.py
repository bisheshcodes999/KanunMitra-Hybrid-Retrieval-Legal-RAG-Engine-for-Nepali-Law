"""KanunMitra API — FastAPI service exposing the RAG core (rag.py) and
serving the web UI (web/). The same endpoints are usable outside a browser
(curl, another frontend, integration tests), so the UI and the logic stay
decoupled.

Run:    uvicorn api:app --reload --port 8000
Web UI: http://localhost:8000/          (the page in web/)
Docs:   http://localhost:8000/docs

Example:
    curl -X POST http://localhost:8000/ask \\
        -H "Content-Type: application/json" \\
        -d '{"question": "How many days of maternity leave do I get?"}'
"""
import json
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import rag

app = FastAPI(
    title="KanunMitra API",
    version="1.0.0",
    description="Ask questions about your organisation's handbook and Nepali "
                "law, grounded in the indexed text, with citations. Not legal "
                "advice.",
)


class Turn(BaseModel):
    role: str
    content: str


class AskRequest(BaseModel):
    question: str
    history: Optional[list[Turn]] = None
    k: int = Field(5, ge=1, le=10)
    # which sources to search: the office handbook, the law, or both
    scope: Literal["all", "handbook", "law"] = "all"


class Source(BaseModel):
    section: str
    label: str
    content_type: str
    title: str
    act: str
    score: float
    text: str = ""


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]
    intent: str


@app.get("/health")
def health():
    """Liveness check — does not verify Ollama/hosted connectivity."""
    return {"status": "ok"}


@lru_cache(maxsize=1)
def _indexed_acts() -> list[str]:
    """Act names in data/chunks.json, in the order they were ingested."""
    path = Path(__file__).parent / "data" / "chunks.json"
    acts = []
    for c in json.loads(path.read_text(encoding="utf-8")):
        if c.get("act") and c["act"] not in acts:
            acts.append(c["act"])
    return acts


ORG_DIR = Path(__file__).parent / "data" / "org"


@lru_cache(maxsize=1)
def _handbook() -> Optional[dict]:
    """The organisation handbook (the first data/org/*.json), or None."""
    files = sorted(ORG_DIR.glob("*.json"))
    return json.loads(files[0].read_text(encoding="utf-8")) if files else None


@app.get("/handbook")
def handbook():
    """The organisation's handbook, chapter by chapter, for the web UI's
    handbook view. Policy ids match the 'Policy N.N' citations in answers."""
    data = _handbook()
    if data is None:
        raise HTTPException(404, "No organisation handbook in data/org/.")
    return data


@app.get("/status")
def status():
    """What the web UI shows in its header: which acts are indexed, and
    whether a model is reachable to answer with (local Ollama, or a hosted
    fallback if one is configured)."""
    hosted = bool(rag.HOSTED_API_URL and rag.HOSTED_API_KEY)
    data = _handbook()
    return {"acts": _indexed_acts(),
            "org": data["org"] if data else None,
            "model_ready": rag._ollama_reachable() or hosted}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    """Non-streaming: returns the full answer, sources, and routed intent
    ('legal', 'meta', or 'chitchat') in one response."""
    history = [t.model_dump() for t in req.history] if req.history else None
    return rag.answer(req.question, history=history, k=req.k, scope=req.scope)


@app.post("/ask/stream")
def ask_stream(req: AskRequest):
    """Streaming: first line is a JSON object with the sources (and intent),
    then raw text chunks of the answer as they're generated."""
    history = [t.model_dump() for t in req.history] if req.history else None
    intent, sources, context = rag._prepare(req.question, history, req.k,
                                            req.scope)

    def event_stream():
        yield json.dumps({"sources": sources, "intent": intent}) + "\n"
        if context is None:
            text = rag.CHITCHAT_REPLY if intent == "chitchat" else rag.META_REPLY
            yield text
            return
        yield from rag._stream_chat(
            rag._build_messages(req.question, context),
            options={"num_ctx": 8192},
        )

    return StreamingResponse(event_stream(), media_type="text/plain")


# The web UI. Mounted last so the API routes above take precedence.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True),
          name="web")
