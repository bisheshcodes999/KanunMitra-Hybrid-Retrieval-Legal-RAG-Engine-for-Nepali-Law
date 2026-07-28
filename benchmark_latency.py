"""Latency benchmarking: measures end-to-end response time and time-to-first-
token (TTFT) for the RAG pipeline, over evals/questions.json.

Run it under different configs to see what each upgrade actually costs, the
same way eval.py measures what each retrieval change costs in accuracy:

    python benchmark_latency.py --limit 10                     # quick baseline
    USE_RERANKER=1 python benchmark_latency.py --limit 10       # with reranker
    LLM_PROVIDER=hosted python benchmark_latency.py --limit 10  # hosted model

Usage:  python benchmark_latency.py [--limit N] [--mode stream|nonstream|both]
"""
import argparse
import json
import os
import time
from pathlib import Path
from statistics import mean, median

import rag


def measure_stream(q: str, k: int = 5) -> dict:
    start = time.perf_counter()
    _, gen = rag.answer_stream(q, k=k)
    first_token_time = None
    chunks = 0
    for _ in gen:
        if first_token_time is None:
            first_token_time = time.perf_counter()
        chunks += 1
    end = time.perf_counter()
    return {
        "ttft": (first_token_time - start) if first_token_time else None,
        "total": end - start,
        "chunks": chunks,
    }


def measure_nonstream(q: str, k: int = 5) -> dict:
    start = time.perf_counter()
    rag.answer(q, k=k)
    return {"total": time.perf_counter() - start}


def _report(label: str, results: list[dict], key: str) -> None:
    vals = [r[key] for r in results if r.get(key) is not None]
    if not vals:
        return
    print(f"{label:<20} mean {mean(vals):6.2f}s   median {median(vals):6.2f}s   "
          f"min {min(vals):6.2f}s   max {max(vals):6.2f}s   (n={len(vals)})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0,
                     help="only run the first N questions (quick test)")
    ap.add_argument("--mode", choices=["stream", "nonstream", "both"],
                     default="both")
    args = ap.parse_args()

    questions = json.loads(
        Path("evals/questions.json").read_text(encoding="utf-8"))
    if args.limit:
        questions = questions[:args.limit]
    n = len(questions)

    stream_results, nonstream_results = [], []
    for i, item in enumerate(questions, 1):
        q = item["q"]
        print(f"[{i}/{n}] {q[:60]}...", flush=True)
        if args.mode in ("stream", "both"):
            stream_results.append(measure_stream(q))
        if args.mode in ("nonstream", "both"):
            nonstream_results.append(measure_nonstream(q))

    print("\n================ LATENCY REPORT ================")
    print(f"USE_RERANKER={os.environ.get('USE_RERANKER', '0')}   "
          f"LLM_PROVIDER={os.environ.get('LLM_PROVIDER', 'auto')}   "
          f"CHAT_MODEL={rag.HOSTED_MODEL or rag.CHAT_MODEL}")
    if stream_results:
        _report("Streaming TTFT", stream_results, "ttft")
        _report("Streaming total", stream_results, "total")
    if nonstream_results:
        _report("Non-stream total", nonstream_results, "total")
    print("\nTTFT = time to first token — what the user actually perceives as "
          "'it started responding'. Compare runs across configs/env vars above "
          "to see what each upgrade costs, same idea as eval.py's accuracy table.")


if __name__ == "__main__":
    main()
