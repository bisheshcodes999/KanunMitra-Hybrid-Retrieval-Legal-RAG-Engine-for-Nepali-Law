"""
Ingestion Script for Legal Acts & Constitution
Supports:
  - Labour Act (Chapters / Sections)
  - Constitution (Parts / Articles)

Usage:
  python ingest.py data/labour_act.pdf --act "Labour Act, 2017 (2074)"
  python ingest.py data/constitution_act.pdf --act "Constitution of Nepal"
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

    # Find Part/Chapter boundaries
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

        # Handle splitting for sections exceeding max context
        parts = []
        if len(body) <= MAX_CHARS:
            parts = [body]
        else:
            p = 0
            while p < len(body):
                parts.append(body[p:p + MAX_CHARS])
                p += MAX_CHARS - OVERLAP

        for j, part in enumerate(parts):
            # Form unique ID using the document prefix
            chunk_id = f"{prefix}_s{sec_num}" + \
                (f"_p{j}" if len(parts) > 1 else "")
            chunks.append({
                "id": chunk_id,
                "act": act_name,
                "chapter_or_part": parent_structure,
                "section_or_article": sec_num,
                "title": title,
                "text": part,
            })
    return chunks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", help="PDF or TXT file of the act/constitution")
    ap.add_argument("--act", required=True, help="Full Title of the Law/Act")
    ap.add_argument("--out", default="data/chunks.json")
    args = ap.parse_args()

    source_path = Path(args.source)
    out_path = Path(args.out)

    if not source_path.exists():
        raise SystemExit(f"Source file not found: {source_path}")

    raw = extract_text(source_path)
    text = clean(raw)
    new_chunks = split_sections(text, args.act)

    if not new_chunks:
        raise SystemExit(
            f"No sections/articles found in {args.source}. Verify PDF extraction quality.")

    # Merge strategy: load existing data/chunks.json or initialize new list
    existing_chunks = []
    if out_path.exists():
        try:
            existing_chunks = json.loads(out_path.read_text(encoding="utf-8"))
            # Filter out old chunks if re-ingesting the exact same act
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

    secs = {c["section_or_article"] for c in new_chunks}
    print(
        f"Added {len(new_chunks)} chunks ({len(secs)} sections/articles) for '{args.act}'.")
    print(f"Total stored chunks in {out_path}: {len(combined_chunks)}")


if __name__ == "__main__":
    main()
