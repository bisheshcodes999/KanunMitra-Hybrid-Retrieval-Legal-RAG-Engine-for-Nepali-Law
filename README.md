# ⚖️ KanunMitra (कानून मित्र) — Ask Nepali Law

A Retrieval-Augmented Generation (RAG) system that answers plain-language
questions about Nepali law — in English or Nepali — grounded in the actual
text of the law, with citations to the exact act and section. Runs **100%
locally** (Ollama), zero API cost, fully private.

> **Problem**: Nepal's laws are public but effectively inaccessible — hundreds
> of PDF pages of legal language. Generic chatbots hallucinate Nepali law
> because it's low-resource content. This system retrieves the real provisions
> and answers only from them — citing sources, refusing to guess.

Currently indexed: **Labour Act, 2017 (2074)** (official Law Commission
English translation) and the **Constitution of Nepal**, in one shared vector
collection.

## How it works
```
law PDF ──ingest.py──▶ section-level chunks (structural chunking by धारा/Section,
                        metadata: act + chapter + section + title) +
                        table chunks (pdfplumber, tagged content_type: table)
        ──index.py───▶ ChromaDB vectors (bge-m3 via Ollama)
question ──rag.py────▶ classify_intent() routes chitchat/meta away from retrieval
                    ──▶ condense_query() folds in chat history for follow-ups
                    ──▶ hybrid retrieval (0.7·vector + 0.3·keyword, dedup by
                        section [+ optional cross-encoder rerank])
                    ──▶ qwen3 answers from retrieved sections ONLY, with
                        citations, streamed token-by-token
                    ──▶ web UI (served by the FastAPI service) shows the answer,
                        with each citation linked to the provision's full text
```

Design decisions worth noting:
- **Structural chunking**: chunks follow the law's own Section boundaries
  instead of fixed character windows — a retrieved chunk is always a complete,
  citable legal provision. Long sections are sub-chunked with overlap.
- **Hybrid retrieval**: legal queries often contain exact terms ("Section 45",
  "provident fund") where keyword matching beats embeddings; scores are blended.
- **Grounded generation**: strict system prompt — answer only from retrieved
  sections, cite everything, refuse when the law doesn't cover the question.
- **Intent routing before retrieval**: a naive RAG loop forces every message —
  including "hi" or "thanks" — through "answer only from retrieved sections,"
  which produces either an awkward non-answer or a forced legal-sounding
  response to a greeting. `classify_intent()` catches chitchat/meta messages
  with a cheap regex fast-path (falling back to one small LLM call only for
  ambiguous short messages) and answers those directly, skipping retrieval
  and generation entirely. See `evals/chitchat_questions.json` / `eval_routing.py`.

## Talking to it, not just querying it

Beyond the original single-shot retrieval pipeline:

- **Conversational memory** — follow-up questions ("what about for
  foreigners?") are condensed into a standalone query using recent chat
  history (`condense_query()`) before retrieval, so context from earlier
  turns isn't lost. The web UI sends the running conversation to `api.py`,
  which passes it in.
- **Optional reranker** — `USE_RERANKER=1` widens the hybrid-retrieval
  candidate pool and re-scores it with a multilingual cross-encoder
  (`BAAI/bge-reranker-v2-m3` by default) before the final top-k cut. Off by
  default since it pulls in `sentence-transformers`/`torch`; measure the
  Recall@k lift with `python eval.py` before deciding it's worth the extra
  dependency.
- **Streaming generation** — `rag.answer_stream()` yields the answer token
  by token instead of blocking on the full completion; the API exposes it
  over `/ask/stream`, and the web UI renders it live.
- **FastAPI service (`api.py`)** — the RAG core (`rag.py`) is shared between
  the web UI and a small API (`/ask`, `/ask/stream`, `/status`, `/health`),
  so the pipeline is usable from `curl`, another frontend, or automated
  tests — not just a browser tab.
- **Hosted fallback for generation** — `LLM_PROVIDER=auto` (default) uses
  local Ollama and only falls back to a hosted OpenAI-compatible endpoint
  (OpenAI, Groq, Together, OpenRouter, ...) if Ollama is unreachable and
  `HOSTED_API_URL`/`HOSTED_API_KEY` are set — useful for demoing the project
  to someone without a local Ollama + model setup. Retrieval/embeddings
  always stay local since they depend on the existing `bge-m3` index.
- **Deterministic language matching** — a Nepali question getting an English
  answer (or vice versa) was a real, observed bug: relying purely on "answer
  in the same language" buried in the system prompt isn't reliable on an 8B
  local model. `detect_language()` checks the question for Devanagari script
  in code, and `_build_messages()` appends an explicit per-request directive
  ("Respond in English." / the Nepali equivalent) instead of leaving it to
  inference — plus a one-shot Nepali example (question, retrieved section,
  and a correctly-cited Nepali answer) to reinforce that citations are just
  as mandatory in Nepali as in English. Measured directly by
  `faithfulness.py`'s language-match check.
- **Table-aware ingestion** — `pypdf`'s plain text extraction reads a PDF
  linearly, so a table (fee schedules, penalty tables, anything row/column
  based) comes out as one flattened stream of words with no link between a
  value and the row it belongs to. `ingest.py` now runs a second pass with
  `pdfplumber`, which is layout-aware and can detect actual table geometry,
  and turns each detected table into its own chunk (converted to markdown,
  tagged `content_type: "table"`) instead of folding it into prose. These
  chunks are retrieved and embedded like any other chunk, but cite as
  "Table (page N)" rather than a section number, since a table has none.
  Charts, diagrams, and scanned/image-only pages aren't handled yet — that
  needs a vision model, not just better text extraction.
- **MCP server (`mcp_server.py`)** — exposes `ask_nepali_law` and
  `list_indexed_laws` as tools over the Model Context Protocol, so any
  MCP-compatible AI assistant can call straight into the retrieval +
  citation pipeline instead of only through the UI or API. Config for
  local MCP clients:
  ```json
  {
    "mcpServers": {
      "kanunmitra": {
        "command": "python",
        "args": ["/path/to/KanunMitra/mcp_server.py"]
      }
    }
  }
  ```

## Evaluation — measured, not assumed

`evals/questions.json`: 60 questions with ground-truth sections/articles, in
three tiers — *easy* (title-keyword questions), *hard* (real-life scenarios
with no legal vocabulary), *nepali* (26 Devanagari questions against the
English law text — expanded from the original 6 to cover more Labour Act
sections, scenario-style questions, and, for the first time, the Constitution
of Nepal — 7 questions with ground truth verified directly against the source
PDF: citizenship (Art. 11), freedom (Art. 17), equality (Art. 18), education
(Art. 31), employment (Art. 33), labour (Art. 34), and rights of the child
(Art. 39)).

**Results across all measured configurations (Recall@5 — was the correct
section among the 5 given to the generator?):**

| Configuration | easy | hard | nepali | OVERALL |
|---|---|---|---|---|
| nomic-embed-text (baseline) | 100% | 93% | 0% | 82% |
| nomic + query translation | 100% | 93% | 83% | 95% |
| nomic + translation + LLM query expansion | 100% | 64% ⚠ | 83% | 85% |
| bge-m3 + translation | 100% | 93% | 83% | 95% |
| **bge-m3, native (FINAL)** | **100%** | **93%** | **100%** | **98%** |

*(Table measured against the original 40-question set, before the `nepali`
tier was expanded to 26 questions including the Constitution — re-run
`python eval.py` to get current numbers against all 60.)*

The experiment story (every change measured with `python eval.py`):

1. **Baseline diagnosis**: with English-only nomic embeddings, Nepali queries
   scored 0% — every Devanagari question retrieved the same irrelevant
   sections (all Nepali text collapsing into one corner of vector space).
2. **Fix v1 — query translation**: detect Devanagari → translate the query
   to English with the local LLM before retrieval. Nepali R@5: 0% → 83%.
3. **Regression caught**: LLM query expansion (rewriting scenarios into
   legal terminology) *dropped* hard-tier R@5 from 93% to 64% — noisy
   rewrites outranked correct sections. Reverted behind `EXPAND_QUERY=1`.
   Lesson: change one variable at a time; the eval set vetoes ideas.
4. **Fix v2 — multilingual embeddings (bge-m3)**: native Devanagari
   retrieval scored *higher than translate-then-retrieve* (Nepali 100% vs
   83%) — translation loses nuance in paraphrase. bge-m3 is now the default
   and the translation step is retired (`TRANSLATE_QUERY=1` to re-enable
   for experiments). Simpler pipeline, faster Nepali queries, +3% overall.

Remaining known miss (1/40): "I refused to stay late and my supervisor
threatened me" → Section 29 (*compulsory overtime*) — the threat/refusal
framing defeats both embedding models. Candidate for a reranker experiment.

### Generation faithfulness (the second half of evaluation)

Retrieval metrics prove the right law reaches the model; `faithfulness.py`
proves the *answers* are honest. It generates a full answer for all 40
questions and checks three properties against the golden dataset:

| Metric | Score | What it means |
|---|---|---|
| Citation accuracy | **90%** (36/40) | answer cites a ground-truth section |
| Citations grounded | **98%** (39/40) | no citation to a section the model wasn't shown |
| Fact accuracy | **92%** (23/25) | verified numbers ("14 weeks", "1.5×", "Rs 700,000") appear correctly |
| Language match | tracked by `check_language_match()` | does a Nepali question get a Nepali answer, and vice versa |

Measured findings:

- **Prompt hardening works**: baseline run had hallucinated citations in
  2/34 answers; adding explicit "cite only provided sections" rules cut it
  to 1/40 (94% → 98% grounded).
- **Failure attribution across harnesses**: the one bad citation on the
  "supervisor threatened me" question traces to the known *retrieval* miss
  (Section 29 never reached the model) — the generation harness and
  retrieval harness agree about whose fault it is.
- **Language-dependent citation behaviour**: two Nepali-language answers
  gave correct information but *no citation at all* — the local model
  drops its citation habit when writing Devanagari. Documented as a known
  limitation; candidate fixes: few-shot Nepali examples in the prompt.
- Two answers were faithful but incomplete (correct section, missing the
  specific number) — a distinct failure mode from hallucination.

### Benchmarking: latency and the no-RAG baseline

Retrieval and faithfulness evals measure *correctness*. Two more scripts
measure the other two things worth knowing before calling a pipeline done:

- **`benchmark_latency.py`** — time-to-first-token and total response time
  over `evals/questions.json`, so upgrades that trade speed for quality
  (the reranker, a hosted fallback) are measured, not assumed. Run it under
  different env vars to compare configs directly:
  ```bash
  python benchmark_latency.py --limit 10
  USE_RERANKER=1 python benchmark_latency.py --limit 10
  ```
- **`benchmark_baseline.py`** — answers the same 40 questions with the
  *same model but zero retrieval*, then reuses `faithfulness.py`'s fact-check
  logic. This is the number that actually justifies building RAG at all:
  it shows what the model gets wrong (or invents) about Nepali labour law
  from its own training data alone, compared against the grounded 92% fact
  accuracy measured with retrieval.
  ```bash
  python benchmark_baseline.py
  ```

### LangSmith (optional)

`faithfulness.py` and `eval.py` stay the source of truth for correctness —
they're tailored to this project's actual failure modes (hallucinated
citations, language mismatch). LangSmith adds two things they don't: a
dataset-backed experiment comparison view (so a bge-m3-vs-nomic or
reranker-on-vs-off comparison is a clickable diff instead of a hand-copied
table) and a trace UI for reading individual answers, useful for the kind
of manual quality read-through that string-matching can't replace.

```bash
pip install langsmith
export LANGSMITH_API_KEY=...            # from smith.langchain.com
python langsmith_build_dataset.py        # pushes evals/questions.json as a dataset
python langsmith_eval.py                 # runs the same checks faithfulness.py uses,
                                          # reused (not reimplemented) as evaluators
```

Note: this sends questions/answers to LangSmith's cloud for the trace/eval
UI — a different tradeoff from the rest of the pipeline, which runs fully
local. `rag.py`'s `@traceable` decorators are inert no-ops unless langsmith
is installed and tracing is explicitly enabled, so nothing changes for
anyone not opting in.

## Setup
```bash
python -m venv venv && venv\Scripts\activate
pip install -r requirements.txt

# Ollama models (one-time)
ollama pull bge-m3          # multilingual embeddings (handles Devanagari natively)
ollama pull qwen3:8b        # generation

# 2. build the pipeline
python ingest.py data/labour_act.pdf --act "Labour Act, 2017 (2074)"
python ingest.py data/org/pandey_innovations.json   # the organisation handbook
python index.py
python eval.py                  # measure retrieval quality
python eval_routing.py          # measure chitchat/meta/legal routing accuracy

# ask away: the web UI and the API run together
uvicorn api:app --reload --port 8000
# then open http://localhost:8000  (API docs at /docs)
```

### Web UI
`web/` is a dependency-free page (HTML, CSS, vanilla JS) served by `api.py`.
It streams answers from `/ask/stream`, turns every citation in an answer into
a link, and shows the cited sections and articles in full in a side column,
so a reader can check the answer against the law. A citation that doesn't
match anything retrieved is shown as unverified. The interface switches
between English and Nepali, and it uses system fonts only, so it loads
nothing from the internet.

### Organisation handbook
KanunMitra can also answer from an organisation's own rules. The sample
organisation is **Pandey Innovations Pvt Ltd** (fictional): its employee
handbook is in `data/org/pandey_innovations.json`, eight chapters and 30
policies covering employment, hours, leave, pay, travel, conduct, IT and
grievances.

- **Handbook** in the web UI lists every policy by chapter, with a search box
  and an "Ask about this policy" button.
- **Ask** searches the handbook and the law together by default. "Handbook
  only" and "Law only" narrow it (`scope` in the API: `all`, `handbook`,
  `law`). With `all`, retrieval takes the best matches from each side, so a
  strong handbook match never pushes the legal position out of the answer.
- Answers cite policies as **Policy 3.2**, shown in green, next to law
  citations in crimson. The prompt tells the model to lead with the
  handbook and to say plainly when the law gives the employee more.
- `GET /handbook` returns the handbook; `/status` names the organisation.

To use your own organisation, replace the JSON (same shape: `org` plus
`chapters` → `policies` with `id`, `title`, `body`), then run
`python ingest.py data/org/<file>.json` and `python index.py`.

### Optional environment variables
| Variable | Default | Purpose |
|---|---|---|
| `OLLAMA_URL` | `http://localhost:11434` | Local Ollama endpoint |
| `EMBED_MODEL` | `bge-m3` | Embedding model (must match the one used in `index.py`) |
| `OLLAMA_MODEL` | `qwen3:8b` | Local generation model |
| `USE_RERANKER` | off | `1` to enable the cross-encoder rerank stage (see above) |
| `RERANK_MODEL` | `BAAI/bge-reranker-v2-m3` | Cross-encoder model, if reranker enabled |
| `SKIP_ROUTING` | off | `1` to force every message through the legal pipeline (disables intent routing) |
| `TRANSLATE_QUERY` / `EXPAND_QUERY` | off | Retrieval-tuning experiments, see Evaluation section |
| `LLM_PROVIDER` | `auto` | `ollama`, `hosted`, or `auto` (prefer local, fall back to hosted if Ollama is down) |
| `HOSTED_API_URL` / `HOSTED_API_KEY` / `HOSTED_MODEL` | — | Any OpenAI-compatible endpoint, for the hosted fallback |

## Roadmap
- [x] Add Constitution of Nepal + National Civil Code (Constitution done; Civil Code pending)
- [x] Nepali-language question support evaluation (Devanagari embedding quality)
- [x] Answer faithfulness eval (are citations correct?)
- [x] Reranker experiment (`USE_RERANKER=1` — measure Recall@k lift with `eval.py`)
- [x] Conversational follow-ups, streaming generation, API layer, hosted fallback
- [x] Table-aware ingestion for documents with fee schedules / tabular data
- [x] LangSmith dataset + experiment tracking (optional, see below)
- [x] Web UI with clickable citations and the cited provisions shown in full
- [x] Organisation handbook: browse an office's policies and ask about them alongside the law
- [ ] Chart/diagram and scanned-page handling (vision model)
- [ ] Link citations to source PDF page numbers
- [ ] National Civil Code ingestion

## Disclaimer
This tool provides legal **information** extracted from official law texts.
It is **not legal advice**. Consult a qualified lawyer for specific situations.
