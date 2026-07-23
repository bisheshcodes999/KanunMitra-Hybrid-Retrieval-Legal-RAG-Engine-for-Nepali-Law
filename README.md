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
English translation).

## How it works
```
law PDF ──ingest.py──▶ section-level chunks (structural chunking by धारा/Section,
                        metadata: act + chapter + section + title)
        ──index.py───▶ ChromaDB vectors (nomic-embed-text via Ollama)
question ──rag.py────▶ hybrid retrieval (0.7·vector + 0.3·keyword, dedup by
                        section) ──▶ qwen3 answers from retrieved sections ONLY,
                        with citations ──▶ Streamlit UI shows answer + sources
```

Design decisions worth noting:
- **Structural chunking**: chunks follow the law's own Section boundaries
  instead of fixed character windows — a retrieved chunk is always a complete,
  citable legal provision. Long sections are sub-chunked with overlap.
- **Hybrid retrieval**: legal queries often contain exact terms ("Section 45",
  "provident fund") where keyword matching beats embeddings; scores are blended.
- **Grounded generation**: strict system prompt — answer only from retrieved
  sections, cite everything, refuse when the law doesn't cover the question.

## Evaluation — measured, not assumed

`evals/questions.json`: 40 questions with ground-truth sections, in three
tiers — *easy* (title-keyword questions), *hard* (real-life scenarios with no
legal vocabulary), *nepali* (Devanagari questions against English law text).

**Results across all measured configurations (Recall@5 — was the correct
section among the 5 given to the generator?):**

| Configuration | easy | hard | nepali | OVERALL |
|---|---|---|---|---|
| nomic-embed-text (baseline) | 100% | 93% | 0% | 82% |
| nomic + query translation | 100% | 93% | 83% | 95% |
| nomic + translation + LLM query expansion | 100% | 64% ⚠ | 83% | 85% |
| bge-m3 + translation | 100% | 93% | 83% | 95% |
| **bge-m3, native (FINAL)** | **100%** | **93%** | **100%** | **98%** |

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

## Setup
```bash
python -m venv venv && venv\Scripts\activate
pip install -r requirements.txt

# Ollama models (one-time)
ollama pull bge-m3          # multilingual embeddings (handles Devanagari natively)
ollama pull qwen3:8b        # generation

# 2. build the pipeline
python ingest.py data/labour_act.pdf
python index.py
python eval.py                  # measure retrieval quality
streamlit run app.py            # ask away
```

## Roadmap
- [ ] Add Constitution of Nepal + National Civil Code
- [ ] Nepali-language question support evaluation (Devanagari embedding quality)
- [ ] Reranker experiment (measure Recall@k lift)
- [ ] Answer faithfulness eval (are citations correct?)
- [ ] Link citations to source PDF page numbers

## Disclaimer
This tool provides legal **information** extracted from official law texts.
It is **not legal advice**. Consult a qualified lawyer for specific situations.
