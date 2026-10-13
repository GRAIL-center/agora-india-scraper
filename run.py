from __future__ import annotations

import argparse
import asyncio
import csv
import json
from pathlib import Path
from typing import Any, Awaitable, Callable

from scrapers.classification import classify_documents
from scrapers.common import CANONICAL_METADATA_FIELDS, normalize_document
from scrapers.enrichment import enrich_documents
from scrapers.summarization import summarize_documents


Scraper = Callable[[], Awaitable[list[dict[str, Any]]]]


async def _scrape_indiaai() -> list[dict[str, Any]]:
    from scrapers.india_indiaai import scrape_indiaai

    return await scrape_indiaai()


async def _scrape_rbi() -> list[dict[str, Any]]:
    from scrapers.rbi import scrape_rbi

    return await scrape_rbi()


async def _scrape_meity() -> list[dict[str, Any]]:
    from scrapers.meity import scrape_meity

    return await scrape_meity()


async def _scrape_niti() -> list[dict[str, Any]]:
    from scrapers.niti import scrape_niti

    return await scrape_niti()


SCRAPERS: dict[str, Scraper] = {
    "indiaai": _scrape_indiaai,
    "rbi": _scrape_rbi,
    "meity": _scrape_meity,
    "niti": _scrape_niti,
}


def _write_csv(documents: list[dict[str, Any]], path: Path) -> None:
    preferred = [
        *CANONICAL_METADATA_FIELDS,
        "summary",
        "summary_method",
        "summary_status",
        "txt_file",
        "text_extraction_status",
        "agora_scope_decision",
        "agora_classification_basis",
        "agora_classification_confidence",
        "agora_classification_reason",
        "agora_manual_review_required",
    ]
    extra = sorted(
        {key for document in documents for key in document} - set(preferred)
    )
    fieldnames = [key for key in preferred if any(key in row for row in documents)] + extra
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for document in documents:
            writer.writerow(
                {
                    key: json.dumps(value, ensure_ascii=False)
                    if isinstance(value, (list, dict))
                    else value
                    for key, value in document.items()
                }
            )


async def _run_scraper(name: str, scraper: Scraper) -> tuple[str, list[dict[str, Any]]]:
    print(f"Running {name} scraper...")
    try:
        return name, await scraper()
    except Exception as exc:
        print(f"{name} scraper failed: {exc}")
        return name, []


async def main(args: argparse.Namespace) -> None:
    print("Starting AGORA India Ingestion Pipeline...")
    selected = {name: SCRAPERS[name] for name in args.sources}
    results = await asyncio.gather(
        *(_run_scraper(name, scraper) for name, scraper in selected.items())
    )

    by_source = dict(results)
    all_documents = [document for _, documents in results for document in documents]
    all_documents = [normalize_document(document) for document in all_documents]
    if args.extract_text or args.summarize:
        print(f"Extracting metadata and clean text into {args.text_dir}...")
        all_documents = await enrich_documents(all_documents, args.text_dir)
        # Extraction libraries return raw MIME values such as ``text/html``;
        # restore the shared output labels and fill any newly discovered data.
        all_documents = [normalize_document(document) for document in all_documents]
    if args.summarize:
        print("Creating short extractive summaries from the cleaned text...")
        all_documents = summarize_documents(
            all_documents,
            sentence_count=args.summary_sentences,
            max_words=args.summary_max_words,
        )
    if args.classify_agora:
        print(
            "Classifying provisional AGORA scope using "
            f"{args.classification_input} evidence..."
        )
        all_documents = classify_documents(
            all_documents,
            input_mode=args.classification_input,
            summary_field=args.summary_field,
        )

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(all_documents, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if args.csv_output:
        _write_csv(all_documents, Path(args.csv_output))

    print(f"Successfully collected {len(all_documents)} policy documents.")
    for name in selected:
        print(f"{name}: {len(by_source[name])}")
    print(f"JSON saved to {output_path}")
    if args.csv_output:
        print(f"Spreadsheet-ready CSV saved to {args.csv_output}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sources",
        nargs="+",
        choices=tuple(SCRAPERS),
        default=list(SCRAPERS),
        help="Scrapers to run (default: all)",
    )
    parser.add_argument("--output", default="agora_india_documents.json")
    parser.add_argument("--csv-output", default="agora_india_documents.csv")
    parser.add_argument(
        "--extract-text",
        action="store_true",
        help="Download source files, discover embedded metadata, and write clean TXT files",
    )
    parser.add_argument("--text-dir", default="text")
    parser.add_argument(
        "--summarize",
        action="store_true",
        help=(
            "Extract text and add a short deterministic summary to each JSON/CSV row"
        ),
    )
    parser.add_argument(
        "--summary-sentences",
        type=int,
        default=3,
        help="Maximum selected sentences per generated summary (default: 3)",
    )
    parser.add_argument(
        "--summary-max-words",
        type=int,
        default=100,
        help="Maximum words per generated summary (default: 100)",
    )
    parser.add_argument(
        "--classify-agora",
        action="store_true",
        help="Add provisional AGORA scope classification fields",
    )
    parser.add_argument(
        "--classification-input",
        choices=("auto", "text", "summary"),
        default="auto",
        help=(
            "Evidence used with metadata: auto prefers text then summary; "
            "text and summary force one comparison mode (default: auto)"
        ),
    )
    parser.add_argument(
        "--summary-field",
        default="summary",
        help="Record field containing a supplied summary (default: summary)",
    )
    return parser.parse_args()


if __name__ == "__main__":
    asyncio.run(main(parse_args()))
