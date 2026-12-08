"""API tests for the handbook endpoints and the scope field. Offline: no
model calls are made (only /handbook, /status and request validation)."""
from fastapi.testclient import TestClient

import api
import rag

client = TestClient(api.app)


def test_handbook_endpoint_serves_the_sample_org():
    data = client.get("/handbook").json()
    assert data["org"]["name"] == "Pandey Innovations Pvt Ltd"
    ids = [p["id"] for ch in data["chapters"] for p in ch["policies"]]
    assert "3.2" in ids and len(ids) == len(set(ids))


def test_status_names_the_org(monkeypatch):
    monkeypatch.setattr(rag, "_ollama_reachable", lambda: False)
    data = client.get("/status").json()
    assert data["org"]["name"] == "Pandey Innovations Pvt Ltd"
    assert "Pandey Innovations Employee Handbook" in data["acts"]


def test_ask_rejects_an_unknown_scope():
    r = client.post("/ask", json={"question": "hi", "scope": "everything"})
    assert r.status_code == 422


def test_ask_passes_scope_through(monkeypatch):
    seen = {}

    def fake_answer(q, history=None, k=5, scope="all"):
        seen["scope"] = scope
        return {"answer": "ok", "sources": [], "intent": "legal"}
    monkeypatch.setattr(rag, "answer", fake_answer)
    r = client.post("/ask", json={"question": "notice period?", "scope": "handbook"})
    assert r.status_code == 200 and seen["scope"] == "handbook"
