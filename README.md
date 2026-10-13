# AGORA India Scraper

Collects AI policy documents from Indian government sources and writes a common JSON/CSV dataset. The current sources are IndiaAI, RBI, MeitY, and NITI Aayog.

## Setup

Python 3.10 or later is recommended.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

## Run

Run all sources:

```bash
python run.py
```

Run only the new MeitY and NITI scrapers:

```bash
python run.py --sources meity niti
```

Also download each source and create cleaned TXT files:

```bash
python run.py --sources meity niti --extract-text
```

Add provisional AGORA scope classification using metadata plus extracted text,
falling back to a supplied summary when text is unavailable:

```bash
python run.py --extract-text --classify-agora
```

To compare the two evidence strategies explicitly, use
`--classification-input text` or `--classification-input summary`. Summary mode
looks for `summary` by default; use `--summary-field FIELD_NAME` when upstream
data uses a different field. The scrapers do not generate summaries themselves.

The default outputs are:

- `agora_india_documents.json`: structured pipeline data.
- `agora_india_documents.csv`: the same data in a spreadsheet-ready format.
- `text/*.txt`: deterministic clean-text files when `--extract-text` is used.

Use `python run.py --help` to change output paths or source selection.

## Common metadata

The pipeline normalizes source-specific data into common columns, including:

- title, author, publisher, and publication date;
- source organization, division, and document type;
- source-page and direct-file URLs;
- file type and language;
- TXT path, page count, extraction status, and character count when text extraction is enabled.

Embedded PDF/HTML metadata is used for author and date discovery when it is present and credible. Institutional government documents use their publishing organization as the author; other sources can leave the author blank rather than guessing.

## Provisional AGORA classification

The optional classifier follows AGORA's published scope: laws, regulations,
standards, and similar governance documents should directly and substantively
address the development, deployment, or use of AI. It treats broad terms such
as “algorithm,” “automation,” “data science,” and “emerging technology” as
ambiguous unless clearer AI evidence is present.

Each classified row receives:

- `agora_scope_decision`: `provisional_in_scope`,
  `provisional_out_of_scope`, or `needs_review`;
- `agora_classification_basis`: `metadata_plus_text`,
  `metadata_plus_summary`, or `metadata_only`;
- a confidence value, a short reason, matched AI and governance terms, and a
  manual-review flag.

The output is triage, not a final screening decision. AGORA's guidance says
that applying “directly and substantively” requires analyst judgment, so
`agora_manual_review_required` is always true. Full authoritative text is the
preferred input; summary mode is a lower-confidence comparison or fallback.

References: [AGORA dataset methodology](https://eto.tech/dataset-docs/agora-dataset/index.html#scope)
and [AGORA scope, intake, and screening guide](https://docs.google.com/document/d/1FFtXijPPcEIo0SQpdzuLN2Nu9E8ETW5VioXNQAeF1YQ/edit).

## Source-specific behavior

MeitY's current page is client-rendered, and its reports can contain several files inside one CMS record. `scrapers/meity.py` queries the structured public endpoint used by MeitY's own frontend and emits one dataset row per file.

NITI Aayog exposes a server-rendered report table with direct PDF links. `scrapers/niti.py` uses its title filters, parses the table fields, applies strict AI keyword matching, and deduplicates the results.

The enrichment stage supports both PDFs and HTML. For PDFs it removes likely repeated headers/footers, repairs line-wrapped hyphenation, and preserves paragraph breaks. A failed or scanned/image-only document is marked on its own row and does not stop the rest of the pipeline. OCR and translation are intentionally left as future stages because they need separate quality checks.

## Tests

Parser tests use local fixtures and do not require network access:

```bash
python -m unittest discover -s tests -v
```
