"""CLI commands for Academic English Knowledge Base (RAG) and Fine-Tuning dataset export.

Usage:
  python -m app.cli academic kb-list
  python -m app.cli academic kb-add path/to/study_guide.pdf
  python -m app.cli academic kb-search "IELTS Task 2 thesis statement"
  python -m app.cli academic export-dataset --format openai --out storage/finetune/academic_openai.jsonl
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from app.services.academic.finetune import (
    CURATED_ACADEMIC_EXAMPLES,
    DatasetFormat,
    export_jsonl,
    load_db_examples,
)
from app.services.academic.knowledge_base import SUPPORTED_KB_EXTENSIONS, get_knowledge_base


def add_parsers(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    acad = subparsers.add_parser("academic", help="Academic English Knowledge Base (RAG) & fine-tuning tools")
    acad_sub = acad.add_subparsers(dest="academic_command", required=True)

    acad_sub.add_parser("kb-list", help="List Academic English Knowledge Base files and chunk counts")

    kb_add = acad_sub.add_parser(
        "kb-add", help="Add a study guide (.md, .txt, .pdf, .docx) to the Knowledge Base"
    )
    kb_add.add_argument("file", help="Path to the file to copy into the knowledge base")

    kb_search = acad_sub.add_parser("kb-search", help="Test RAG retrieval against the Knowledge Base")
    kb_search.add_argument("query", help="Search query")
    kb_search.add_argument("--top-k", type=int, default=3, help="Number of chunks to return")

    exp = acad_sub.add_parser("export-dataset", help="Export Academic English fine-tuning JSONL dataset")
    exp.add_argument(
        "--format",
        choices=[f.value for f in DatasetFormat],
        default=DatasetFormat.OPENAI.value,
        help="Target fine-tuning format (openai or gemini)",
    )
    exp.add_argument(
        "--out",
        default="storage/finetune/academic_english.jsonl",
        help="Output JSONL file path",
    )
    exp.add_argument(
        "--include-db",
        action="store_true",
        help="Also include anonymized conversation turns from the PostgreSQL database",
    )


async def run(args: argparse.Namespace) -> int:
    cmd = args.academic_command
    if cmd == "kb-list":
        kb = get_knowledge_base()
        files = kb.list_files()
        if not files:
            print(f"No knowledge base files found in {kb.directory}")
            return 0
        print(f"Knowledge Base directory: {kb.directory}\n")
        for info in files:
            print(f"  - {info.name} ({info.chunks} chunks, {info.size_bytes} bytes)")
        return 0

    if cmd == "kb-add":
        src = Path(args.file).expanduser().resolve()
        if not src.is_file():
            print(f"Error: file not found: {src}")
            return 1
        if src.suffix.lower() not in SUPPORTED_KB_EXTENSIONS:
            allowed = ", ".join(sorted(SUPPORTED_KB_EXTENSIONS))
            print(f"Error: unsupported file type '{src.suffix}'. Allowed: {allowed}")
            return 1
        kb = get_knowledge_base()
        kb.directory.mkdir(parents=True, exist_ok=True)
        dest = kb.directory / src.name
        shutil.copy2(src, dest)
        kb.reload_if_changed()
        print(f"Added {dest.name} to Knowledge Base ({kb.directory})")
        return 0

    if cmd == "kb-search":
        kb = get_knowledge_base()
        hits = kb.search(args.query, top_k=args.top_k)
        if not hits:
            print("No matching chunks found.")
            return 0
        for idx, hit in enumerate(hits, start=1):
            print(f"--- Hit {idx}: {hit.source} (chunk {hit.index}) ---")
            print(hit.content[:500])
            print()
        return 0

    if cmd == "export-dataset":
        examples = list(CURATED_ACADEMIC_EXAMPLES)
        if args.include_db:
            from app.database.session import SessionLocal, engine

            async with SessionLocal() as db:
                db_examples = await load_db_examples(db)
            await engine.dispose()
            examples.extend(db_examples)
            print(f"Loaded {len(db_examples)} conversation turn(s) from database.")

        out_path = Path(args.out)
        fmt = DatasetFormat(args.format)
        count = export_jsonl(examples, out_path, fmt=fmt)
        print(f"Exported {count} Academic English training examples ({fmt.value}) -> {out_path.resolve()}")
        return 0

    return 1
