"""Routing evaluation: measures whether classify_intent() correctly separates
real legal questions from chitchat/meta messages, so retrieval + generation
only run when they're actually needed.

Usage:  python eval_routing.py
"""
import json
from pathlib import Path

from rag import classify_intent


def main():
    path = Path("evals/chitchat_questions.json")
    if not path.exists():
        raise SystemExit("Error: 'evals/chitchat_questions.json' not found.")

    items = json.loads(path.read_text(encoding="utf-8"))
    correct = 0
    misses = []

    for item in items:
        got = classify_intent(item["q"])
        if got == item["expect"]:
            correct += 1
        else:
            misses.append((item["q"], item["expect"], got))

    n = len(items)
    print(f"Routing accuracy: {correct}/{n} ({correct/n:.0%})")

    if misses:
        print("\nMisses (question | expected | got):")
        for q, exp, got in misses:
            print(f"  {q!r}: expected {exp!r}, got {got!r}")
    else:
        print("No misses.")


if __name__ == "__main__":
    main()
