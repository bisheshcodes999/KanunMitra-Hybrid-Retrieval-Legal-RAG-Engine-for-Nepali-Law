"""No-RAG baseline: answers the same evals/questions.json with the SAME
model but ZERO retrieval — no indexed sections, no grounding, just whatever
the model already "knows" about Nepali law. Its fact accuracy and citation
behaviour compare directly against faithfulness.py's grounded results,
showing what retrieval is actually buying in this pipeline.

Usage:  python benchmark_baseline.py            (add --limit 5 for a quick test)
"""
import argparse
import json
from pathlib import Path

import rag
from faithfulness import check_facts, extract_citations

NO_RAG_SYSTEM = (
    "You are a helpful assistant. Answer the user's question about Nepali "
    "law as best you can from your own knowledge. If you cite a specific "
    "section or article number, only do so if you are confident it is "
    "correct — otherwise don't cite one."
)


def answer_no_rag(question: str) -> str:
    return rag._chat(
        [{"role": "system", "content": NO_RAG_SYSTEM},
         {"role": "user", "content": question}],
        options={"num_ctx": 4096},
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0,
                     help="only run the first N questions (quick test)")
    args = ap.parse_args()

    questions = json.loads(
        Path("evals/questions.json").read_text(encoding="utf-8"))
    if args.limit:
        questions = questions[:args.limit]
    n = len(questions)

    fact_n = fact_ok = 0
    attempted_citation = 0
    problems = []

    for i, item in enumerate(questions, 1):
        print(f"[{i}/{n}] {item['q'][:60]}...", flush=True)
        try:
            text = answer_no_rag(item["q"])
        except Exception as e:
            problems.append(("ERROR", item["q"], str(e)))
            continue

        if extract_citations(text):
            attempted_citation += 1

        facts = item.get("facts")
        if facts:
            fact_n += 1
            missing = check_facts(text, facts)
            if not missing:
                fact_ok += 1
            else:
                problems.append(
                    ("MISSING_OR_WRONG_FACT", item["q"], f"answer lacks: {missing}"))

    print("\n================ NO-RAG BASELINE REPORT ================")
    print(f"Model: {rag.HOSTED_MODEL or rag.CHAT_MODEL}  "
          f"(no retrieval — zero grounding, model's own knowledge only)")
    print(f"Questions run:                {n}")
    if fact_n:
        print(f"Fact accuracy (no RAG):       {fact_ok}/{fact_n}  "
              f"({fact_ok/fact_n:.0%})")
        print("  -> compare directly to faithfulness.py's grounded fact "
              "accuracy (92% at last measurement) to see what retrieval "
              "is worth in this pipeline.")
    print(f"Answers with a citation attempted: {attempted_citation}/{n}  "
          "(unverifiable without retrieval — any citation here is the "
          "model guessing, since it was never shown the actual law text)")
    if problems:
        print(f"\nProblems ({len(problems)}):")
        for kind, q, detail in problems:
            print(f"  [{kind}] {q!r}\n      {detail}")
    else:
        print("\nNo problems found.")


if __name__ == "__main__":
    main()
