"""RAG core: intent routing, hybrid retrieval (vector + keyword [+ optional
rerank]), conversational query condensation, and grounded, cited generation —
streaming or not, against local Ollama or a hosted OpenAI-compatible fallback.

CLI test:  python rag.py "How many days of maternity leave do I get?"
"""

import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path
import chromadb

# ---------- optional LangSmith tracing (see langsmith_eval.py) ----------
# @traceable is inert unless langsmith is installed AND LANGSMITH_TRACING=1
# is set, so this has zero effect on anyone not opting into it.
try:
    from langsmith import traceable
except ImportError:
    def traceable(*targs, **tkwargs):
        if targs and callable(targs[0]):
            return targs[0]

        def _wrap(fn):
            return fn
        return _wrap

OLLAMA_URL = os.environ.get(
    "OLLAMA_URL", "http://localhost:11434").strip().rstrip("/")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "bge-m3").strip()
CHAT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:8b")
DB_DIR = "db"
# one collection per embedding model (A/B experiments); ':latest' normalized
COLLECTION = "nepali_law_" + re.sub(r"\W+", "_",
                                    EMBED_MODEL.removesuffix(":latest"))

# ---------- hosted fallback (generation only — embeddings stay local) ----------
# LLM_PROVIDER: "ollama" (always local), "hosted" (always the hosted endpoint),
# or "auto" (prefer local, fall back to hosted only if Ollama is unreachable
# AND hosted credentials are configured). Any OpenAI-compatible endpoint works
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "auto").strip().lower()
HOSTED_API_URL = os.environ.get("HOSTED_API_URL", "").strip().rstrip("/")
HOSTED_API_KEY = os.environ.get("HOSTED_API_KEY", "").strip()
HOSTED_MODEL = os.environ.get("HOSTED_MODEL", "").strip()


def _get_collection(client):
    """New per-model naming, with fallback to the legacy 'nepali_law'
    collection so pre-experiment indexes keep working."""
    try:
        return client.get_collection(COLLECTION)
    except Exception:
        return client.get_collection("nepali_law")


_col = None


def _collection():
    """Opens the Chroma collection once per process instead of per question."""
    global _col
    if _col is None:
        _col = _get_collection(chromadb.PersistentClient(path=DB_DIR))
    return _col


# Passing the system message to the LLM model in the RAG pipeline
SYSTEM = """You are a workplace and legal information assistant for the employees
of an organisation in Nepal. The provided LEGAL SECTIONS can contain two kinds
of source: the organisation's own Employee Handbook (cited as Policy N.N) and
Nepali law (cited as Section N or Article N).
Answer the user's question using ONLY the provided sections, articles and policies.

Rules:
- Cite every claim with the source name and section, article or policy number, e.g. (Labour Act 2017, Section 45), (Constitution of Nepal, Article 16) or (Employee Handbook, Policy 3.2).
- When a question is about the employee's own workplace (leave, pay, hours,
  conduct, expenses, IT), lead with what the Employee Handbook says, then give
  the legal position from the law if it is provided.
- If a handbook policy gives the employee less than the law, say plainly that
  the law prevails and state the legal minimum.
- Some provided LEGAL SECTIONS are tables (fee schedules, rate tables, etc.),
  labeled "Table (page N)" instead of a section number — if a fact comes from
  one, cite it the same way, e.g. (Labour Act 2017, Table (page 12)).
- Cite ONLY section/article/policy/table references that appear in the LEGAL SECTIONS provided below.
  Citing any section/article not present there is a serious error — before writing a
  citation, verify that exact number appears in the provided text.
- If the provided provisions do not answer the question, say clearly that the
  handbook and the law provided do not cover it — NEVER invent legal provisions.
- When multiple sections/articles are provided, cite the one that actually contains
  the specific rule you are stating, not a neighbouring section.
- Answer in the same language as the question (English or Nepali) — a
  language directive is appended to every question to make this explicit;
  follow it exactly, including in Nepali answers where citations are just
  as mandatory as in English ones.
- Be precise with numbers (days, percentages, amounts) — quote them exactly.
- End with: "This is legal information, not legal advice."
"""

# One-shot example demonstrating a Nepali question answered correctly IN
# NEPALI, with a citation — local models otherwise tend to drop their
# citation habit specifically when writing Devanagari (a measured, known
# failure mode; see faithfulness.py's language-match check).
_FEWSHOT_NEPALI_CONTEXT = (
    "[Labour Act, 2017 (2074), Section 44 (Sick leave)]\n"
    "44. Sick leave: (1) Every worker shall be entitled to twelve days of paid "
    "sick leave in a year."
)
_FEWSHOT_NEPALI_Q = "मलाई वर्षमा कति दिन बिरामी बिदा पाइन्छ?"
_FEWSHOT_NEPALI_A = (
    "तपाईंले वर्षमा १२ दिन तलबसहितको बिरामी बिदा पाउनुहुन्छ "
    "(Labour Act 2017, Section 44)।\n\n"
    "This is legal information, not legal advice."
)

CHITCHAT_REPLY = (
    "Hi! I'm KanunMitra — I answer questions about your office's rules and "
    "Nepali law, grounded in the actual text I have indexed (the **Pandey "
    "Innovations Employee Handbook**, the **Labour Act, 2017 (2074)** and the "
    "**Constitution of Nepal**), with citations to the exact policy, section "
    "or article.\n\n"
    "I don't handle general conversation, but ask me anything about leave, "
    "pay, working hours, expenses, conduct, labour rights or constitutional "
    "provisions and I'll do my best.\n\n"
    "This is legal information, not legal advice."
)

META_REPLY = (
    "I'm a retrieval-augmented assistant for your office's rules and Nepali "
    "law. When you ask a question, I search the handbook and the indexed acts "
    "for the relevant policies, sections and articles, then answer using only "
    "that retrieved text — citing each one, and refusing to guess if nothing "
    "I have covers it. Currently indexed: **Pandey Innovations Employee "
    "Handbook**, **Labour Act, 2017 (2074)** and **Constitution of Nepal**. "
    "Everything runs locally; your questions never leave your computer "
    "unless you've configured a hosted fallback model.\n\n"
    "This is legal information, not legal advice."
)


def _post(path, payload, timeout=300):
    req = urllib.request.Request(
        f"{OLLAMA_URL}{path}", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


# ---------- provider routing (Ollama <-> hosted OpenAI-compatible) ----------

_REACH_TTL = 30.0          # seconds to trust the last reachability check
_reach_cache = {"at": 0.0, "ok": False}


def _ollama_reachable() -> bool:
    """Cached for _REACH_TTL seconds — one question makes several LLM calls,
    and probing Ollama (up to 3s when it's down) before each one adds up."""
    now = time.monotonic()
    if now - _reach_cache["at"] < _REACH_TTL:
        return _reach_cache["ok"]
    try:
        urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=3)
        ok = True
    except Exception:
        ok = False
    _reach_cache.update(at=now, ok=ok)
    return ok


def _use_hosted() -> bool:
    if LLM_PROVIDER == "hosted":
        return True
    if LLM_PROVIDER == "ollama":
        return False
    # auto: prefer local; only use hosted if local is down and hosted is configured
    return bool(HOSTED_API_URL and HOSTED_API_KEY) and not _ollama_reachable()


def _ollama_chat(messages: list[dict], options: dict | None = None) -> str:
    payload = {"model": CHAT_MODEL, "messages": messages,
               "stream": False, "think": False, "keep_alive": "30m"}
    if options:
        payload["options"] = options
    resp = _post("/api/chat", payload)
    return resp["message"].get("content", "").strip()


def _hosted_chat(messages: list[dict], options: dict | None = None) -> str:
    body = {"model": HOSTED_MODEL or CHAT_MODEL, "messages": messages}
    if options and "num_predict" in options:
        body["max_tokens"] = options["num_predict"]
    req = urllib.request.Request(
        f"{HOSTED_API_URL}/chat/completions", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {HOSTED_API_KEY}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        resp = json.loads(r.read())
    return resp["choices"][0]["message"]["content"].strip()


def _chat(messages: list[dict], options: dict | None = None) -> str:
    """Non-streaming chat completion, routed to hosted or local Ollama."""
    if _use_hosted():
        try:
            return _hosted_chat(messages, options)
        except Exception:
            pass  # fall through and try local as a last resort
    return _ollama_chat(messages, options)


def _ollama_chat_stream(messages: list[dict], options: dict | None = None):
    payload = {"model": CHAT_MODEL, "messages": messages,
               "stream": True, "think": False, "keep_alive": "30m"}
    if options:
        payload["options"] = options
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        for line in r:
            line = line.strip()
            if not line:
                continue
            chunk = json.loads(line)
            delta = chunk.get("message", {}).get("content", "")
            if delta:
                yield delta
            if chunk.get("done"):
                break


def _hosted_chat_stream(messages: list[dict], options: dict | None = None):
    body = {"model": HOSTED_MODEL or CHAT_MODEL,
            "messages": messages, "stream": True}
    req = urllib.request.Request(
        f"{HOSTED_API_URL}/chat/completions", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {HOSTED_API_KEY}"})
    with urllib.request.urlopen(req, timeout=300) as r:
        for raw in r:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            data = line[len("data:"):].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except Exception:
                continue
            delta = chunk.get("choices", [{}])[0].get(
                "delta", {}).get("content", "")
            if delta:
                yield delta


def _stream_chat(messages: list[dict], options: dict | None = None):
    """Streaming chat completion (generator of text deltas), routed to
    hosted or local Ollama."""
    if _use_hosted():
        started = False
        try:
            for delta in _hosted_chat_stream(messages, options):
                started = True
                yield delta
            return
        except Exception:
            # Only fall back if nothing reached the user yet — restarting on
            # Ollama after a partial hosted answer would print it twice.
            if started:
                raise
    yield from _ollama_chat_stream(messages, options)


def _llm_short(prompt: str) -> str:
    """One short, fast LLM call (no thinking, capped output)."""
    try:
        return _chat([{"role": "user", "content": prompt}],
                     options={"num_predict": 120})
    except Exception:
        return ""


# ---------- intent routing (Phase 3) ----------
# Avoids forcing every message through the "answer only from retrieved
# sections" pipeline — greetings/thanks/meta questions get a direct,
# canned reply instead of an awkward legal non-answer.

GREETING_RE = re.compile(
    r"^\s*(hi+|hello+|hey+|yo|hola|namaste|namaskar)\b", re.I)
THANKS_RE = re.compile(
    r"\b(thank(s| you)( (very|so) much)?|dhanyabad|thanks a lot)\b", re.I)
BYE_RE = re.compile(
    r"^\s*(bye+|goodbye|see you( later)?|ok(ay)? bye|thanks?,? bye)\b", re.I)
META_RE = re.compile(
    r"\b(who are you|what are you|what (can|do) you (do|help)|"
    r"what can you help( me)?( with)?|"
    r"what is this (app|tool|thing|system)\b|"
    r"how (do|does) (you|this( app| tool| thing)?) work|"
    r"what (data|laws?|acts?|rules|policies) (do you have|are (you )?indexed|have you indexed)|"
    r"what can (i|you) ask)\b", re.I)


def classify_intent(query: str) -> str:
    """Returns 'legal', 'meta', or 'chitchat'. Cheap regex fast-path first;
    falls back to one fast LLM classification call for anything ambiguous.
    Fails open to 'legal' so an unclear signal never blocks a real question."""
    q = query.strip()
    if not q:
        return "chitchat"
    short = len(q.split()) <= 5
    if short and (GREETING_RE.match(q) or BYE_RE.match(q)):
        return "chitchat"
    if THANKS_RE.search(q) and short:
        return "chitchat"
    if META_RE.search(q):
        return "meta"
    if os.environ.get("SKIP_ROUTING") == "1":
        return "legal"
    # Only bother with a classification call for short, ambiguous messages —
    # anything long enough to be a real question is almost certainly legal.
    if len(q.split()) > 12:
        return "legal"
    label = _llm_short(
        "Classify the user's message into exactly one label: LEGAL, META, or "
        "CHITCHAT.\n"
        "LEGAL = a question about Nepali law, labour rights, the Constitution, "
        "the user's office rules or company policies (leave, pay, hours, "
        "dress code, expenses, conduct, IT), or a real-life situation a law "
        "or workplace policy might cover.\n"
        "META = a question about the assistant itself (what it can do, how it "
        "works, what data/laws it has).\n"
        "CHITCHAT = greetings, thanks, small talk, or anything unrelated to law.\n"
        f"Reply with ONLY the single label word.\n\nMessage: {query}"
    ).strip().upper()
    if "CHITCHAT" in label:
        return "chitchat"
    if "META" in label:
        return "meta"
    return "legal"


# ---------- conversational memory (Phase 3) ----------

def condense_query(query: str, history: list[dict] | None) -> str:
    """Rewrites a follow-up question into a standalone one using recent
    chat history, so retrieval doesn't miss context like 'what about that?'.
    No-op (fast) when there's no history."""
    if not history:
        return query
    recent = history[-3:]
    convo = "\n".join(f"{h['role']}: {h['content']}" for h in recent)
    rewritten = _llm_short(
        "Given this recent conversation and a new follow-up message, rewrite "
        "the follow-up as a standalone question that includes any implied "
        "context (replace pronouns like 'that' or partial phrases like 'what "
        "about X' with the actual subject from the conversation). If the "
        "follow-up is already standalone, return it unchanged. Reply with "
        "ONLY the rewritten question, in the same language as the follow-up.\n\n"
        f"CONVERSATION:\n{convo}\n\nFOLLOW-UP: {query}")
    return rewritten if rewritten else query


# ---------- query preprocessing (Phase 2 tuning) ----------

DEVANAGARI_RE = re.compile(r"[ऀ-ॿ]")


def detect_language(text: str) -> str:
    """'nepali' if text contains Devanagari script, else 'english'. Used to
    make the generation language an explicit, deterministic directive rather
    than something the model has to infer from a system-prompt instruction."""
    return "nepali" if DEVANAGARI_RE.search(text) else "english"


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


def _cite_tag(meta: dict) -> str:
    """Human-readable citation tag for a chunk: 'Section 45', 'Article 16',
    'Policy 3.2' for an organisation handbook, or 'Table (page N)' for chunks
    pulled out of a table rather than prose."""
    if meta.get("content_type") == "policy":
        return f"Policy {get_sec_num(meta)}"
    if meta.get("content_type") == "table":
        return f"Table (page {meta.get('page', '?')})"
    label = "Article" if "constitution" in meta.get("act", "").lower() else "Section"
    return f"{label} {get_sec_num(meta)}"


# ---------- reranker (Phase 3, optional — USE_RERANKER=1) ----------
# Off by default: adds a heavy dependency (sentence-transformers + torch).
# When enabled, widens the candidate pool and re-scores it with a
# multilingual cross-encoder, which is a stronger (and slower) relevance
# signal than the hybrid vector+keyword score alone.

_reranker = None


def _get_reranker():
    global _reranker
    if _reranker is None:
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as e:
            raise RuntimeError(
                "USE_RERANKER=1 requires sentence-transformers. Install with:\n"
                "  pip install sentence-transformers"
            ) from e
        model_name = os.environ.get("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
        _reranker = CrossEncoder(model_name)
    return _reranker


def rerank(query: str, candidates: list[dict], k: int) -> list[dict]:
    if os.environ.get("USE_RERANKER") != "1" or not candidates:
        return candidates[:k]
    ce = _get_reranker()
    pairs = [(query, c["text"]) for c in candidates]
    scores = ce.predict(pairs)
    for c, s in zip(candidates, scores):
        c["rerank_score"] = float(s)
    return sorted(candidates, key=lambda c: -c["rerank_score"])[:k]


SCOPES = ("all", "handbook", "law")
# Chroma metadata filters: the handbook is every content_type == "policy"
# chunk; the law is everything else (prose sections/articles and tables).
_SCOPE_WHERE = {"handbook": {"content_type": "policy"},
                "law": {"content_type": {"$ne": "policy"}}}


@traceable(name="retrieve")
def retrieve(query: str, k: int = 5, scope: str = "law") -> list[dict]:
    """Hybrid retrieval: vector search widened, re-scored with keyword overlap,
    optionally reranked with a cross-encoder before the final top-k cut.

    scope: "law" (the acts only — the default, so the law evals are not
    affected by the handbook), "handbook" (the organisation's policies only),
    or "all", which takes up to k from each so a workplace question gets both
    the office rule and the legal position, rather than one side crowding the
    other out of the top k."""
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}")
    col = _collection()

    q_en = translate_if_nepali(query)
    queries = [q_en]
    if os.environ.get("EXPAND_QUERY") == "1":
        expanded = legal_expand(q_en)
        if expanded and expanded.lower() != q_en.lower():
            queries.append(expanded)

    vecs = _post("/api/embed", {"model": EMBED_MODEL, "input": queries},
                 timeout=60)["embeddings"]
    if scope == "all":
        per_side = max(2, (k + 1) // 2)
        hand = _search(col, query, queries, vecs, per_side, "handbook")
        law = _search(col, query, queries, vecs, per_side, "law")
        return sorted(hand + law, key=lambda h: -h["score"])
    return _search(col, query, queries, vecs, k, scope)


def _search(col, query, queries, vecs, k, scope):
    """One filtered vector search + keyword re-score + dedupe + rerank."""
    best = {}  # chunk id -> scored entry
    for q, qvec in zip(queries, vecs):
        res = col.query(query_embeddings=[qvec], n_results=min(k * 3, 30),
                        where=_SCOPE_WHERE[scope],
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

    # Dedupe by section/article number; widen the pool first if a reranker
    # will make the final cut so it has real candidates to discriminate between.
    pool_size = k * 3 if os.environ.get("USE_RERANKER") == "1" else k
    # Key on (act, number): Labour Act Section 16 and Constitution Article 16
    # are different provisions and must not knock each other out. For a long
    # section split into parts, the best-scoring part is kept (list is sorted).
    seen, out = set(), []
    for s in scored:
        key = (s["meta"].get("act", ""), get_sec_num(s["meta"]))
        if key not in seen:
            seen.add(key)
            out.append(s)
        if len(out) == pool_size:
            break
    return rerank(query, out, k)


def _prepare(query: str, history: list[dict] | None, k: int,
             scope: str = "all"):
    """Shared setup for answer()/answer_stream(): routes intent, and — for
    real legal questions — condenses the query with history, retrieves, and
    builds the citation context. Returns (intent, sources, context_or_None)."""
    intent = classify_intent(query)
    if intent != "legal":
        return intent, [], None

    standalone_query = condense_query(query, history) if history else query
    hits = retrieve(standalone_query, k, scope)

    context_blocks = []
    for h in hits:
        tag = _cite_tag(h["meta"])
        context_blocks.append(
            f"[{h['meta'].get('act', '')}, {tag} "
            f"({h['meta'].get('title', '')})]\n{h['text']}"
        )
    context = "\n\n---\n\n".join(context_blocks)
    sources = [{"section": get_sec_num(h["meta"]),
                "label": _cite_tag(h["meta"]),
                "content_type": h["meta"].get("content_type", "prose"),
                "title": h["meta"].get("title", ""),
                "act": h["meta"].get("act", ""),
                "score": round(h["score"], 3),
                # the provision text itself, so a UI can show what was cited
                "text": h["text"]} for h in hits]
    return intent, sources, context


def _build_messages(query: str, context: str) -> list[dict]:
    """Builds the message list sent to the generation model: system prompt,
    a one-shot Nepali example (question + cited answer, in Nepali), then the
    real question with an explicit, deterministic language directive appended
    — rather than leaving language-matching to inference from the system
    prompt alone, which local models don't always follow reliably."""
    lang = detect_language(query)
    directive = ("कृपया उत्तर पूर्ण रूपमा नेपाली भाषामा (देवनागरी लिपिमा) दिनुहोस्, "
                 "अंग्रेजीमा होइन। उद्धरण (citation) दिन नबिर्सनुहोस्।"
                 if lang == "nepali" else
                 "Respond in English.")
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"LEGAL SECTIONS:\n{_FEWSHOT_NEPALI_CONTEXT}\n\n"
         f"QUESTION: {_FEWSHOT_NEPALI_Q}"},
        {"role": "assistant", "content": _FEWSHOT_NEPALI_A},
        {"role": "user", "content": f"LEGAL SECTIONS:\n{context}\n\n"
         f"QUESTION: {query}\n\n{directive}"},
    ]


@traceable(name="answer")
def answer(query: str, history: list[dict] | None = None, k: int = 5,
           scope: str = "all") -> dict:
    """Non-streaming answer. `history` is a list of {"role","content"} dicts
    from earlier turns (optional) used to condense follow-up questions.
    `scope` picks the sources: "all", "handbook" or "law" (see retrieve)."""
    intent, sources, context = _prepare(query, history, k, scope)
    if context is None:
        text = CHITCHAT_REPLY if intent == "chitchat" else META_REPLY
        return {"answer": text, "sources": [], "intent": intent}

    text = _chat(_build_messages(query, context), options={"num_ctx": 8192})
    return {"answer": text, "sources": sources, "intent": intent}


def answer_stream(query: str, history: list[dict] | None = None, k: int = 5,
                  scope: str = "all"):
    """Streaming answer. Returns (sources, generator) — sources are known
    immediately (retrieval happens before generation starts), and the
    generator yields answer text as it streams in."""
    intent, sources, context = _prepare(query, history, k, scope)
    if context is None:
        text = CHITCHAT_REPLY if intent == "chitchat" else META_REPLY

        def _canned():
            yield text
        return sources, _canned()

    def _gen():
        yield from _stream_chat(
            _build_messages(query, context),
            options={"num_ctx": 8192},
        )
    return sources, _gen()


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "How many days of maternity leave do I get?"
    result = answer(q)
    print(result["answer"])
    print("\nIntent:", result["intent"])
    print("Sources:", [(s["section"], s["title"])
          for s in result["sources"]])
