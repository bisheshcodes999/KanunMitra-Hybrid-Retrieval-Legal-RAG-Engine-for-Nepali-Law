"""KanunMitra API — FastAPI service exposing the same RAG core as the
Streamlit UI (app.py), so the pipeline is usable outside a browser (curl,
another frontend, integration tests) and the UI and the logic stay decoupled.

Run:    uvicorn api:app --reload --port 8000
Docs:   http://localhost:8000/docs

Example:
    curl -X POST http://localhost:8000/ask \\
        -H "Content-Type: application/json" \\
        -d '{"question": "How many days of maternity leave do I get?"}'
"""
import json
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import rag

app = FastAPI(
    title="KanunMitra API",
    version="1.0.0",
    description="Ask questions about Nepali law, grounded in indexed acts, "
                "with citations. Not legal advice.",
)


class Turn(BaseModel):
    role: str
    content: str


class AskRequest(BaseModel):
    question: str
    history: Optional[list[Turn]] = None
    k: int = 5


class Source(BaseModel):
    section: str
    title: str
    act: str
    score: float


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]
    intent: str


@app.get("/health")
def health():
    """Liveness check — does not verify Ollama/hosted connectivity."""
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    """Non-streaming: returns the full answer, sources, and routed intent
    ('legal', 'meta', or 'chitchat') in one response."""
    history = [t.model_dump() for t in req.history] if req.history else None
    return rag.answer(req.question, history=history, k=req.k)


@app.post("/ask/stream")
def ask_stream(req: AskRequest):
    """Streaming: first line is a JSON object with the sources (and intent),
    then raw text chunks of the answer as they're generated."""
    history = [t.model_dump() for t in req.history] if req.history else None
    intent, sources, context = rag._prepare(req.question, history, req.k)

    def event_stream():
        yield json.dumps({"sources": sources, "intent": intent}) + "\n"
        if context is None:
            text = rag.CHITCHAT_REPLY if intent == "chitchat" else rag.META_REPLY
            yield text
            return
        yield from rag._stream_chat(
            [{"role": "system", "content": rag.SYSTEM},
             {"role": "user", "content": f"LEGAL SECTIONS:\n{context}\n\n"
              f"QUESTION: {req.question}"}],
            options={"num_ctx": 8192},
        )

    return StreamingResponse(event_stream(), media_type="text/plain")
