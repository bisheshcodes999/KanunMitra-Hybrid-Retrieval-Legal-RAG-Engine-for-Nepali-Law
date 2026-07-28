"""Faithfulness evaluation — the second half of the eval story.

eval.py measures whether the right sections REACH the model (retrieval).
This measures whether the model's ANSWERS are correct and honest (generation):

  1. Citation accuracy  — does the answer cite a ground-truth section?
  2. Citation grounding — is every cited section actually among the retrieved
     sources? (a citation to a section the model never saw = hallucinated)
  3. Fact accuracy      — do the key facts verified from the act's text
     ("14 weeks", "10 percent", "1.5 times"...) appear in the answer?
     Checked only for the 25 questions with a "facts" field; alternatives
     separated by "|" (English / Nepali numerals both accepted).
  4. Language match     — does a Nepali question actually get answered in
     Nepali, and an English one in English? Complements citation/fact
     accuracy since a correct-but-wrong-language answer isn't a good answer.

NOTE: this runs full generation for every question — expect 10–20 minutes
on a local model.

Usage:  python faithfulness.py            (add --limit 5 for a quick test)
"""

import argparse
import json
import re
import time
from pathlib import Path

from rag import answer, detect_language

CITE_RE = re.compile(r"(?:Section|section|सेक्सन|दफा|धारा)\s*([\d०-९]{1,3})")
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def extract_citations(text: str) -> set[str]:
    """Cited section numbers, Devanagari numerals normalized to ASCII."""
    return {m.translate(DEVANAGARI_DIGITS) for m in CITE_RE.findall(text)}


def check_facts(text: str, facts: list[str]) -> list[str]:
    """Return the facts NOT found in the answer (empty list = all present)."""
    low = text.lower()
    missing = []
    for fact in facts:
        if not any(alt.strip().lower() in low for alt in fact.split("|")):
            missing.append(fact)
    return missing


def check_language_match(question: str, text: str) -> bool:
    """True if the answer's language (Nepali/Devanagari vs English) matches
    the question's — a Nepali question should get a Nepali answer, and
    vice versa, not just a correct answer in the wrong language."""
    return detect_language(question) == detect_language(text)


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
    cite_ok = grounded_ok = lang_ok = 0
    fact_n = fact_ok = 0
    problems = []

    for i, item in enumerate(questions, 1):
        expected = set(item.get("expected_sections")
                       or [item.get("expected_section")])
        print(f"[{i}/{n}] {item['q'][:60]}...", flush=True)
        result = None
        for attempt in range(3):          # retry: Ollama can drop mid-run
            try:
                result = answer(item["q"])
                break
            except Exception as e:
                err = str(e)
                if attempt < 2:
                    print(f"    retry {attempt + 1}/2 after error: {err[:60]}",
                          flush=True)
                    time.sleep(15)
        if result is None:
            problems.append(("ERROR", item["q"], err))
            continue
        text = result["answer"]
        retrieved = {s["section"] for s in result["sources"]}
        cited = extract_citations(text)

        # 1. citation accuracy: cites at least one ground-truth section
        if cited & expected:
            cite_ok += 1
        else:
            problems.append(("BAD_CITATION", item["q"],
                             f"expected {sorted(expected)}, cited {sorted(cited) or 'none'}"))

        # 2. grounding: no citation to a section that was never retrieved
        phantom = cited - retrieved
        if not phantom:
            grounded_ok += 1
        else:
            problems.append(("HALLUCINATED_CITATION", item["q"],
                             f"cited {sorted(phantom)} not among retrieved {sorted(retrieved)}"))

        # 3. fact accuracy (where verified facts exist)
        facts = item.get("facts")
        if facts:
            fact_n += 1
            missing = check_facts(text, facts)
            if not missing:
                fact_ok += 1
            else:
                problems.append(("MISSING_FACT", item["q"],
                                 f"answer lacks: {missing}"))

        # 4. language match: Nepali question -> Nepali answer, and vice versa
        # (only meaningful when the question actually reached generation)
        if result.get("intent", "legal") == "legal":
            if check_language_match(item["q"], text):
                lang_ok += 1
            else:
                problems.append(("LANGUAGE_MISMATCH", item["q"],
                                 f"question is {detect_language(item['q'])}, "
                                 f"answer is {detect_language(text)}"))

    print("\n================ FAITHFULNESS REPORT ================")
    print(f"Questions run:          {n}")
    print(f"Citation accuracy:      {cite_ok}/{n}  ({cite_ok/n:.0%})")
    print(f"Citations grounded:     {grounded_ok}/{n}  ({grounded_ok/n:.0%})")
    print(f"Language match:         {lang_ok}/{n}  ({lang_ok/n:.0%})")
    if fact_n:
        print(f"Fact accuracy:          {fact_ok}/{fact_n}  ({fact_ok/fact_n:.0%})"
              f"   (over {fact_n} questions with verified facts)")
    if problems:
        print(f"\nProblems ({len(problems)}):")
        for kind, q, detail in problems:
            print(f"  [{kind}] {q!r}\n      {detail}")
    else:
        print("\nNo problems found.")


if __name__ == "__main__":
    main()
