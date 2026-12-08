"""Pushes evals/questions.json to LangSmith as a versioned dataset, so
retrieval/reranker/embedding-model experiments can be compared side by side
in the LangSmith UI instead of by hand-copying eval.py's console output into
a table (which is how the README's comparison table was built).

Requires a free LangSmith API key (smith.langchain.com) set as
LANGSMITH_API_KEY. Re-running this script refreshes the dataset in place
rather than creating duplicates.

Usage:  python langsmith_build_dataset.py [--name kanunmitra-questions]
"""
import argparse
import json
from pathlib import Path

from langsmith import Client

from eval import expected_of


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="kanunmitra-questions")
    args = ap.parse_args()

    questions = json.loads(
        Path("evals/questions.json").read_text(encoding="utf-8"))
    client = Client()

    try:
        dataset = client.create_dataset(
            dataset_name=args.name,
            description="KanunMitra eval set: easy/hard/nepali legal "
                        "questions with ground-truth sections/articles and "
                        "verified facts (mirrors evals/questions.json).",
        )
        print(f"Created dataset '{args.name}'")
    except Exception:
        dataset = client.read_dataset(dataset_name=args.name)
        for ex in client.list_examples(dataset_id=dataset.id):
            client.delete_example(ex.id)
        print(f"Dataset '{args.name}' already exists — refreshed its examples")

    examples = [
        {
            "inputs": {"question": item["q"]},
            "outputs": {
                "expected_sections": sorted(expected_of(item)),
                "facts": item.get("facts"),
                "difficulty": item.get("difficulty", "easy"),
            },
        }
        for item in questions
    ]
    client.create_examples(dataset_id=dataset.id, examples=examples)
    print(f"Pushed {len(examples)} examples to '{args.name}'")


if __name__ == "__main__":
    main()
