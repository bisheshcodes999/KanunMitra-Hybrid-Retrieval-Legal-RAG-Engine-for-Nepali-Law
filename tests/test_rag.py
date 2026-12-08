"""Offline tests for rag.py — no Ollama, no hosted model, no vector DB.
Network calls and the Chroma collection are replaced with fakes."""
import pytest

import rag

LABOUR = "Labour Act, 2017 (2074)"
CONST = "Constitution of Nepal"


class FakeCollection:
    """Mimics chromadb's col.query() return shape for a fixed set of chunks."""

    def __init__(self, chunks):
        # chunks: list of (id, act, number, distance)
        self.chunks = chunks

    def query(self, **kwargs):
        return {
            "ids": [[c[0] for c in self.chunks]],
            "documents": [[f"text of {c[0]}" for c in self.chunks]],
            "metadatas": [[{"act": c[1], "section_or_article": c[2],
                            "title": c[0]} for c in self.chunks]],
            "distances": [[c[3] for c in self.chunks]],
        }


@pytest.fixture
def fake_backend(monkeypatch):
    """Point retrieve() at a fake collection and a fake embedding call."""
    def install(chunks):
        monkeypatch.setattr(rag, "_col", FakeCollection(chunks))
        monkeypatch.setattr(
            rag, "_post",
            lambda path, payload, timeout=0: {
                "embeddings": [[0.0]] * len(payload["input"])})
    monkeypatch.delenv("USE_RERANKER", raising=False)
    monkeypatch.delenv("EXPAND_QUERY", raising=False)
    monkeypatch.delenv("TRANSLATE_QUERY", raising=False)
    return install


# ---------- retrieval ----------

def test_same_number_in_different_acts_is_kept(fake_backend):
    fake_backend([("labour_s16", LABOUR, "16", 0.1),
                  ("const_s16", CONST, "16", 0.2)])
    hits = rag.retrieve("anything", k=5)
    assert {h["meta"]["act"] for h in hits} == {LABOUR, CONST}


def test_split_parts_of_one_section_keep_only_the_best(fake_backend):
    fake_backend([("labour_s45_p0", LABOUR, "45", 0.4),
                  ("labour_s45_p1", LABOUR, "45", 0.1)])
    hits = rag.retrieve("anything", k=5)
    assert len(hits) == 1
    assert hits[0]["meta"]["title"] == "labour_s45_p1"


def test_retrieve_respects_k_and_sorts_by_score(fake_backend):
    fake_backend([(f"labour_s{i}", LABOUR, str(i), i / 10) for i in range(1, 8)])
    hits = rag.retrieve("anything", k=3)
    assert [h["meta"]["section_or_article"] for h in hits] == ["1", "2", "3"]
    assert hits[0]["score"] >= hits[1]["score"] >= hits[2]["score"]


# ---------- streaming fallback ----------

def _fallback_setup(monkeypatch, hosted):
    monkeypatch.setattr(rag, "_use_hosted", lambda: True)
    monkeypatch.setattr(rag, "_hosted_chat_stream", hosted)
    monkeypatch.setattr(rag, "_ollama_chat_stream",
                        lambda m, o=None: iter(["LOCAL ANSWER"]))


def test_stream_falls_back_when_hosted_fails_before_output(monkeypatch):
    def hosted(m, o=None):
        raise ConnectionError("down")
        yield  # pragma: no cover — makes this a generator
    _fallback_setup(monkeypatch, hosted)
    assert list(rag._stream_chat([])) == ["LOCAL ANSWER"]


def test_stream_does_not_restart_after_partial_output(monkeypatch):
    def hosted(m, o=None):
        yield "Hello "
        raise ConnectionError("dropped")
    _fallback_setup(monkeypatch, hosted)
    out = []
    with pytest.raises(ConnectionError):
        for delta in rag._stream_chat([]):
            out.append(delta)
    assert out == ["Hello "]


def test_stream_uses_hosted_when_it_works(monkeypatch):
    _fallback_setup(monkeypatch, lambda m, o=None: iter(["A", "B"]))
    assert list(rag._stream_chat([])) == ["A", "B"]


# ---------- reachability cache ----------

def test_ollama_reachability_is_cached(monkeypatch):
    calls = []

    def fake_urlopen(*a, **k):
        calls.append(1)
        raise OSError("refused")
    monkeypatch.setattr(rag.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(rag, "_reach_cache", {"at": float("-inf"), "ok": False})
    assert rag._ollama_reachable() is False
    assert rag._ollama_reachable() is False
    assert len(calls) == 1


# ---------- intent routing (regex fast path only) ----------

@pytest.fixture
def no_llm(monkeypatch):
    def fail(*a, **k):
        raise AssertionError("LLM should not be called on the fast path")
    monkeypatch.setattr(rag, "_llm_short", fail)


@pytest.mark.parametrize("msg", ["hi", "Hello!", "namaste", "thanks", "bye", ""])
def test_chitchat_fast_path(no_llm, msg):
    assert rag.classify_intent(msg) == "chitchat"


@pytest.mark.parametrize("msg", ["who are you", "what can you help me with",
                                 "what laws do you have"])
def test_meta_fast_path(no_llm, msg):
    assert rag.classify_intent(msg) == "meta"


def test_long_question_is_legal_without_llm(no_llm):
    q = ("My employer has not paid my overtime for three months, what does "
         "the law say I can do about it?")
    assert rag.classify_intent(q) == "legal"


def test_failed_llm_classification_fails_open_to_legal(monkeypatch):
    monkeypatch.delenv("SKIP_ROUTING", raising=False)
    monkeypatch.setattr(rag, "_llm_short", lambda prompt: "")
    assert rag.classify_intent("maternity leave days?") == "legal"


# ---------- helpers ----------

def test_detect_language():
    assert rag.detect_language("मलाई कति बिदा पाइन्छ?") == "nepali"
    assert rag.detect_language("How much leave do I get?") == "english"


@pytest.mark.parametrize("meta,expected", [
    ({"act": LABOUR, "section_or_article": "45"}, "Section 45"),
    ({"act": CONST, "section_or_article": "16"}, "Article 16"),
    ({"act": LABOUR, "content_type": "table", "page": "12"}, "Table (page 12)"),
])
def test_cite_tag(meta, expected):
    assert rag._cite_tag(meta) == expected


def test_build_messages_adds_language_directive():
    ne = rag._build_messages("मलाई कति बिदा पाइन्छ?", "ctx")
    en = rag._build_messages("How much leave?", "ctx")
    assert "नेपाली" in ne[-1]["content"]
    assert en[-1]["content"].endswith("Respond in English.")
    assert ne[0]["role"] == "system"


def test_chitchat_answer_needs_no_backend(no_llm):
    result = rag.answer("hi")
    assert result == {"answer": rag.CHITCHAT_REPLY, "sources": [],
                      "intent": "chitchat"}


def test_sources_include_provision_text(fake_backend, no_llm):
    fake_backend([("labour_s45", LABOUR, "45", 0.1)])
    intent, sources, context = rag._prepare(
        "My employer refuses maternity leave, how many weeks am I entitled to by law?",
        None, 5)
    assert intent == "legal"
    assert sources[0]["text"] == "text of labour_s45"
    assert "text of labour_s45" in context
