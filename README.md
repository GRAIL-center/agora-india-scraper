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

Create short summaries from the cleaned text and add them to the JSON and CSV:

```bash
python run.py --summarize
```

`--summarize` automatically enables text extraction. Summaries contain up to
three representative source sentences and 100 words by default. Adjust those
limits with `--summary-sentences` and `--summary-max-words`.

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

Every row uses the same core columns, in the same order:

- `title`, `author`, `published_date`, `source`, `publisher`, `division`;
- `document_type`, `language`, `url`, `source_page_url`, `file_url`, `file_type`;
- generated `summary`, `summary_method`, and `summary_status` when summarization is enabled;
- TXT path, page count, extraction status, and character count when text extraction is enabled.

Dates are converted to `YYYY-MM-DD`, `YYYY-MM`, or `YYYY` when the source
provides enough information. Missing dates remain blank rather than being
invented. Institutional records use the publishing organization as the author,
including IndiaAI and RBI. For a web-only item, `file_url` contains the direct
HTML page and `file_type` is `Web page`; PDFs retain their direct download URL.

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

To explicitly classify using the generated summaries rather than full text:

```bash
python run.py --summarize --classify-agora --classification-input summary
```

## Automated summaries

The summary stage is local, deterministic, and extractive: it ranks sentences
from the cleaned document text, selects the most representative ones, and
keeps them in their original order. It does not call an external model or add
facts that are absent from the source. `summary_status` identifies documents
where extraction failed or no readable text was available.

References: [AGORA dataset methodology](https://eto.tech/dataset-docs/agora-dataset/index.html#scope)
and [AGORA scope, intake, and screening guide](https://docs.google.com/document/d/1FFtXijPPcEIo0SQpdzuLN2Nu9E8ETW5VioXNQAeF1YQ/edit).

## Source-specific behavior

MeitY and NITI use the same canonical source-search terms: `artificial
intelligence`, `AI`, `machine learning`, and `deepfake`. RBI's listing pages use
the shared AI relevance matcher, which includes specific variants such as
generative AI, large language models, and responsible AI while avoiding false
matches such as the word “air.”

IndiaAI records use the organization as author and publisher, the listing page
as `source_page_url`, the article/report page as `file_url`, and the URL section
to distinguish News, Research Reports, and AI Standards. A publication date is
extracted from the listing text when present.

MeitY's current page is client-rendered, and its reports can contain several files inside one CMS record. `scrapers/meity.py` queries the structured public endpoint used by MeitY's own frontend and emits one dataset row per file.

NITI Aayog exposes a server-rendered report table with direct PDF links. `scrapers/niti.py` uses its title filters, parses the table fields, applies strict AI keyword matching, and deduplicates the results.

The enrichment stage supports both PDFs and HTML. For PDFs it removes likely repeated headers/footers, repairs line-wrapped hyphenation, and preserves paragraph breaks. A failed or scanned/image-only document is marked on its own row and does not stop the rest of the pipeline. OCR and translation are intentionally left as future stages because they need separate quality checks.

## Tests

Parser tests use local fixtures and do not require network access:

```bash
python -m unittest discover -s tests -v
```
