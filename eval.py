"""Retrieval evaluation: Recall@k over evals/questions.json, with difficulty
breakdown (easy = title-keyword questions, hard = scenario paraphrases,
nepali = Devanagari questions testing embedding quality).
"""
# importing the libraries:

import json
from collections import defaultdict
from pathlib import Path
from rag import retrieve


def expected_of(item):
    if "expected_sections" in item:
        return set(str(s) for s in item["expected_sections"])
    if "expected_articles" in item:
        return set(str(s) for s in item["expected_articles"])
    return {str(item["expected_section"])}


def main():
    questions_path = Path("evals/questions.json")
    if not questions_path.exists():
        raise SystemExit("Error: 'evals/questions.json' not found.")

    questions = json.loads(questions_path.read_text(encoding="utf-8"))
    stats = defaultdict(lambda: {"n": 0, "r1": 0, "r3": 0, "r5": 0})
    failures = []

    for item in questions:
        exp = expected_of(item)
        diff = item.get("difficulty", "easy")
        results = retrieve(item["q"], k=5)

        # Safely extracting section or article numbers from result metadata
        sections = [
            str(r["meta"].get("section_or_article")
                or r["meta"].get("section") or "")
            for r in results
        ]

        s = stats[diff]
        s["n"] += 1
        if exp & set(sections[:1]):
            s["r1"] += 1
        if exp & set(sections[:3]):
            s["r3"] += 1
        if exp & set(sections[:5]):
            s["r5"] += 1
        else:
            failures.append((diff, item["q"], sorted(exp), sections))

    total = {"n": 0, "r1": 0, "r3": 0, "r5": 0}
    print(f"{'difficulty':<10} {'n':>3} {'R@1':>7} {'R@3':>7} {'R@5':>7}")
    for diff in ("easy", "hard", "nepali"):
        if diff not in stats:
            continue
        s = stats[diff]
        for k in total:
            total[k] += s[k]
        print(f"{diff:<10} {s['n']:>3} {s['r1']/s['n']:>6.0%} "
              f"{s['r3']/s['n']:>6.0%} {s['r5']/s['n']:>6.0%}")
    n = total["n"]
    if n > 0:
        print(f"{'OVERALL':<10} {n:>3} {total['r1']/n:>6.0%} "
              f"{total['r3']/n:>6.0%} {total['r5']/n:>6.0%}")

    if failures:
        print("\nMisses (difficulty | question | expected | got):")
        for diff, q, exp, got in failures:
            print(f"  [{diff}] {q!r}\n      expected {exp}, got {got}")


if __name__ == "__main__":
    main()
