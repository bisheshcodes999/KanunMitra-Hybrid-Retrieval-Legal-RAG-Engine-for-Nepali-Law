"""
Ingestion Script for Legal Acts & Constitution
Supports:
  - Labour Act (Chapters / Sections)
  - Constitution (Parts / Articles)

  - An organisation's handbook (Chapters / Policies), as structured JSON

Usage:
  python ingest.py data/labour_act.pdf --act "Labour Act, 2017 (2074)"
  python ingest.py data/constitution_act.pdf --act "Constitution of Nepal"
  python ingest.py data/org/pandey_innovations.json
Output: Appends to data/chunks.json
"""

import argparse
import json
import re
from pathlib import Path

MAX_CHARS = 2400          # split very long sections beyond this
OVERLAP = 300

PAGE_ARTIFACTS = [
    re.compile(r"^\s*www\.lawcommission\.gov\.np\s*$", re.M),
    re.compile(r"^\s*\d{1,3}\s*$", re.M),          # bare page numbers
]

# Flexible regex matching both 'Chapter 1' / 'Part 3' and 'Section 1.' / 'Article 16.'
STRUCTURE_HEAD_RE = re.compile(
    r"^\s*(?:Chapter|Part)\s*[-–]?\s*(\d+|[IVXLCDM]+)\s*$", re.I | re.M)
SECTION_RE = re.compile(r"^\s*(\d{1,3})\.\s+([A-Z][^:\n]{2,120}):", re.M)


def extract_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    return path.read_text(encoding="utf-8", errors="replace")


def _rows_to_markdown(rows: list[list]) -> str:
    """Convert a pdfplumber table (list of rows, each a list of cells) into a
    markdown table string. Cells can be None (merged/empty cells) — normalize
    those to '' rather than letting them corrupt the row."""
    rows = [[(cell or "").strip().replace("\n", " ") for cell in row]
            for row in rows if row]
    rows = [r for r in rows if any(r)]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    header, *body = rows
    lines = ["| " + " | ".join(header) + " |",
             "| " + " | ".join(["---"] * width) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in body]
    return "\n".join(lines)


def extract_tables(path: Path, act_name: str) -> list[dict]:
    """Pull tables out as their own chunks via pdfplumber, which is
    layout-aware (it can see the grid/whitespace that separates cells) —
    unlike pypdf's plain extract_text(), which reads a table as one linear
    stream of words and silently scrambles which value belongs to which row.

    Each table becomes its own chunk (content_type='table'), tagged with the
    page it came from since tables don't have a section number to cite."""
    if path.suffix.lower() != ".pdf":
        return []
    import pdfplumber
    prefix = create_act_prefix(act_name)
    chunks = []
    with pdfplumber.open(str(path)) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            for t_idx, table in enumerate(page.extract_tables(), start=1):
                md = _rows_to_markdown(table)
                if not md:
                    continue
                chunks.append({
                    "id": f"{prefix}_table_p{page_num}_{t_idx}",
                    "act": act_name,
                    "content_type": "table",
                    "chapter_or_part": None,
                    "section_or_article": f"table-p{page_num}-{t_idx}",
                    "page": page_num,
                    "title": f"Table (page {page_num})",
                    "text": md,
                })
    return chunks


def clean(text: str) -> str:
    for rx in PAGE_ARTIFACTS:
        text = rx.sub("", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def create_act_prefix(act_name: str) -> str:
    """Creates a short, clean prefix for unique IDs (e.g., 'const' or 'labour')."""
    words = act_name.lower().split()
    return re.sub(r"[^a-z0-9]", "", words[0]) if words else "doc"


def split_sections(text: str, act_name: str) -> list[dict]:
    chunks = []
    prefix = create_act_prefix(act_name)

    # Part/Chapter boundaries, found up front so each section can look up its parent
    structure_heads = [(m.start(), m.group(1))
                       for m in STRUCTURE_HEAD_RE.finditer(text)]

    def get_parent_head(pos):
        cur = None
        for start, num in structure_heads:
            if start <= pos:
                cur = num
            else:
                break
        return cur

    sections = list(SECTION_RE.finditer(text))
    for i, m in enumerate(sections):
        start = m.start()
        end = sections[i + 1].start() if i + 1 < len(sections) else len(text)
        body = text[start:end].strip()
        sec_num, title = m.group(1), m.group(2).strip()
        parent_structure = get_parent_head(start)

        # Sections longer than MAX_CHARS get split, with overlap so a fact
        # sitting right on the boundary doesn't get cut out of both halves
        parts = []
        if len(body) <= MAX_CHARS:
            parts = [body]
        else:
            p = 0
            while p < len(body):
                parts.append(body[p:p + MAX_CHARS])
                p += MAX_CHARS - OVERLAP

        for j, part in enumerate(parts):
            # Chunk ID built from the document prefix, so IDs stay unique across acts
            chunk_id = f"{prefix}_s{sec_num}" + \
                (f"_p{j}" if len(parts) > 1 else "")
            chunks.append({
                "id": chunk_id,
                "act": act_name,
                "content_type": "prose",
                "chapter_or_part": parent_structure,
                "section_or_article": sec_num,
                "title": title,
                "text": part,
            })
    return chunks


def handbook_chunks(handbook: dict) -> list[dict]:
    """One chunk per policy of an organisation handbook (see
    data/org/*.json). The text starts with the policy title, the same way an
    act's section text starts with its heading, so both embed alike."""
    org = handbook["org"]
    prefix = f"org_{org['id']}"
    chunks = []
    for chapter in handbook["chapters"]:
        for pol in chapter["policies"]:
            chunks.append({
                "id": f"{prefix}_p{pol['id'].replace('.', '_')}",
                "act": org["act"],
                "content_type": "policy",
                "chapter_or_part": chapter["num"],
                "section_or_article": pol["id"],
                "title": pol["title"],
                "text": f"{pol['title']}: {pol['body']}",
            })
    return chunks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", help="PDF or TXT file of the act/constitution")
    ap.add_argument("--act", help="Full title of the law/act (PDF/TXT only; "
                    "a handbook JSON names itself)")
    ap.add_argument("--out", default="data/chunks.json")
    args = ap.parse_args()

    source_path = Path(args.source)
    out_path = Path(args.out)

    if not source_path.exists():
        raise SystemExit(f"Source file not found: {source_path}")

    if source_path.suffix.lower() == ".json":
        handbook = json.loads(source_path.read_text(encoding="utf-8"))
        args.act = handbook["org"]["act"]
        section_chunks, table_chunks = handbook_chunks(handbook), []
    else:
        if not args.act:
            raise SystemExit("--act is required for a PDF or TXT source.")
        text = clean(extract_text(source_path))
        section_chunks = split_sections(text, args.act)
        table_chunks = extract_tables(source_path, args.act)
    new_chunks = section_chunks + table_chunks

    if not new_chunks:
        raise SystemExit(
            f"No sections/articles/tables found in {args.source}. Verify PDF extraction quality.")

    # Existing data/chunks.json gets loaded as the merge base (or a fresh
    # list starts if it doesn't exist yet)
    existing_chunks = []
    if out_path.exists():
        try:
            existing_chunks = json.loads(out_path.read_text(encoding="utf-8"))
            # Old chunks for this exact act get dropped here, so re-ingesting
            # the same act replaces them instead of duplicating them
            existing_chunks = [
                c for c in existing_chunks if c.get("act") != args.act]
        except Exception as e:
            print(
                f"Warning: Failed to parse existing {out_path} ({e}). Overwriting...")

    combined_chunks = existing_chunks + new_chunks

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(combined_chunks, ensure_ascii=False, indent=1),
        encoding="utf-8"
    )

    secs = {c["section_or_article"] for c in section_chunks}
    print(
        f"Added {len(new_chunks)} chunks ({len(secs)} sections/articles, "
        f"{len(table_chunks)} tables) for '{args.act}'.")
    print(f"Total stored chunks in {out_path}: {len(combined_chunks)}")


if __name__ == "__main__":
    main()
