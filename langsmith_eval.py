"""Runs KanunMitra's full pipeline against the LangSmith-hosted dataset
(built by langsmith_build_dataset.py) and scores it with the same checks
faithfulness.py already uses — citation accuracy, citation grounding
(hallucination detection), fact accuracy, and language match — reused here
rather than reimplemented, so both harnesses agree by construction. Results
land as a comparable, shareable experiment in the LangSmith UI instead of
console output that has to be copied into a table by hand.
"""

import argparse
import itertools
from langsmith import Client
import rag
from faithfulness import check_facts, extract_citations, check_language_match


def target(inputs: dict) -> dict:
    result = rag.answer(inputs["question"])
    return {
        "answer": result["answer"],
        "sources": [s["section"] for s in result["sources"]],
        "intent": result["intent"],
    }


def citation_accuracy(outputs: dict, reference_outputs: dict) -> bool:
    """Does the answer cite at least one ground-truth section?"""
    expected = set(reference_outputs.get("expected_sections") or [])
    cited = extract_citations(outputs["answer"])
    return bool(cited & expected)


def citation_grounded(outputs: dict) -> bool:
    """No citation to a section that was never retrieved — the same
    hallucinated-citation check faithfulness.py runs."""
    cited = extract_citations(outputs["answer"])
    retrieved = set(outputs["sources"])
    return not (cited - retrieved)


def fact_accuracy(outputs: dict, reference_outputs: dict):
    """None (skipped) for questions with no verified facts attached."""
    facts = reference_outputs.get("facts")
    if not facts:
        return None
    return not check_facts(outputs["answer"], facts)


def language_match(inputs: dict, outputs: dict) -> bool:
    """Nepali question -> Nepali answer, and vice versa. Chitchat/meta
    replies are exempt since there's no retrieved-language question to match."""
    if outputs["intent"] != "legal":
        return True
    return check_language_match(inputs["question"], outputs["answer"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="kanunmitra-questions")
    ap.add_argument("--limit", type=int, default=0,
                    help="only run the first N examples (quick test)")
    args = ap.parse_args()

    client = Client()
    data = client.list_examples(dataset_name=args.name)
    if args.limit:
        data = itertools.islice(data, args.limit)

    results = client.evaluate(
        target,
        data=data,
        evaluators=[citation_accuracy, citation_grounded,
                    fact_accuracy, language_match],
        experiment_prefix="kanunmitra",
        max_concurrency=2,
    )
    print(results)


if __name__ == "__main__":
    main()
