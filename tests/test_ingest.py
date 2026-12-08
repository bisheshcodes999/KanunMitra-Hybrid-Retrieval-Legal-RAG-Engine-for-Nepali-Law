"""Tests for ingest.py's parsing helpers and the committed data/chunks.json."""
import json
from pathlib import Path

import ingest

DATA = Path(__file__).resolve().parent.parent / "data"
CHUNKS = DATA / "chunks.json"
HANDBOOK = DATA / "org" / "pandey_innovations.json"
INDEXED_ACTS = {"Labour Act, 2017 (2074)", "Constitution of Nepal",
                "Pandey Innovations Employee Handbook"}


SAMPLE = """Chapter 1
1. Short title and commencement: This Act may be called the Sample Act.
2. Definitions: In this Act, unless the subject or context otherwise requires,
"worker" means a person who works.
Chapter 2
3. Working hours: No worker shall be required to work more than eight hours.
"""


def test_split_sections_finds_numbers_titles_and_chapters():
    chunks = ingest.split_sections(SAMPLE, "Sample Act, 2026")
    assert [c["section_or_article"] for c in chunks] == ["1", "2", "3"]
    assert chunks[0]["title"] == "Short title and commencement"
    assert [c["chapter_or_part"] for c in chunks] == ["1", "1", "2"]
    assert chunks[0]["id"] == "sample_s1"
    assert "eight hours" in chunks[2]["text"]


def test_long_section_is_split_with_overlap():
    body = "4. Long section: " + "word " * 1000
    chunks = ingest.split_sections(body, "Sample Act, 2026")
    assert len(chunks) > 1
    assert [c["id"] for c in chunks[:2]] == ["sample_s4_p0", "sample_s4_p1"]
    assert all(len(c["text"]) <= ingest.MAX_CHARS for c in chunks)
    # the overlap region appears at the end of one part and start of the next
    assert chunks[0]["text"][-ingest.OVERLAP:] == chunks[1]["text"][:ingest.OVERLAP]


def test_clean_strips_page_artifacts():
    raw = "Text\n  12  \nwww.lawcommission.gov.np\nMore   text\n\n\n\nEnd"
    out = ingest.clean(raw)
    assert "lawcommission" not in out
    assert "12" not in out
    assert "More text" in out
    assert "\n\n\n" not in out


def test_rows_to_markdown_handles_none_and_ragged_rows():
    md = ingest._rows_to_markdown([["Fee", "Amount"], ["Licence", None],
                                   ["Renewal"], [None, None]])
    assert md.splitlines() == [
        "| Fee | Amount |",
        "| --- | --- |",
        "| Licence |  |",
        "| Renewal |  |",
    ]


def test_rows_to_markdown_empty():
    assert ingest._rows_to_markdown([[None, None]]) == ""


def test_handbook_chunks_one_per_policy():
    handbook = {"org": {"id": "acme", "act": "Acme Handbook"},
                "chapters": [{"num": "1", "title": "Leave", "policies": [
                    {"id": "1.1", "title": "Sick leave", "body": "Twelve days.\n\nWith a note."},
                    {"id": "1.2", "title": "Home leave", "body": "Eighteen days."}]}]}
    chunks = ingest.handbook_chunks(handbook)
    assert [c["id"] for c in chunks] == ["org_acme_p1_1", "org_acme_p1_2"]
    assert chunks[0]["content_type"] == "policy"
    assert chunks[0]["section_or_article"] == "1.1"
    assert chunks[0]["chapter_or_part"] == "1"
    assert chunks[0]["text"].startswith("Sick leave: Twelve days.")


def test_committed_handbook_is_indexed_in_full():
    handbook = json.loads(HANDBOOK.read_text(encoding="utf-8"))
    policy_ids = {p["id"] for ch in handbook["chapters"] for p in ch["policies"]}
    chunks = json.loads(CHUNKS.read_text(encoding="utf-8"))
    indexed = {c["section_or_article"] for c in chunks
               if c["act"] == handbook["org"]["act"]}
    assert indexed == policy_ids


def test_committed_chunks_only_contain_real_acts():
    chunks = json.loads(CHUNKS.read_text(encoding="utf-8"))
    assert chunks
    assert {c["act"] for c in chunks} == INDEXED_ACTS


def test_committed_chunk_ids_are_unique_and_complete():
    chunks = json.loads(CHUNKS.read_text(encoding="utf-8"))
    ids = [c["id"] for c in chunks]
    assert len(ids) == len(set(ids))
    for c in chunks:
        assert c["text"].strip()
        assert c.get("section_or_article") or c.get("section")
