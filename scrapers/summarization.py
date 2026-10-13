"""Deterministic short summaries generated from locally extracted document text."""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any


SUMMARY_METHOD = "extractive_sentence_ranking"
WORD_PATTERN = re.compile(r"[A-Za-z][A-Za-z'-]{2,}")
SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])|[\r\n]+")
BOILERPLATE_PATTERN = re.compile(
    r"\b(?:about us|all rights reserved|contact us|contribute|cookie|copyright|"
    r"follow us|know more|my account|privacy policy|share on|sign in|skip to|"
    r"terms of use)\b",
    re.IGNORECASE,
)
STOP_WORDS = {
    "about",
    "after",
    "again",
    "also",
    "among",
    "and",
    "are",
    "because",
    "been",
    "before",
    "being",
    "between",
    "both",
    "but",
    "can",
    "could",
    "did",
    "does",
    "each",
    "for",
    "from",
    "had",
    "has",
    "have",
    "into",
    "its",
    "may",
    "more",
    "most",
    "not",
    "other",
    "our",
    "shall",
    "should",
    "such",
    "than",
    "that",
    "the",
    "their",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "under",
    "using",
    "was",
    "were",
    "which",
    "will",
    "with",
    "would",
}


def _read_text(document: dict[str, Any], limit: int = 500_000) -> str:
    for field in ("text", "full_text"):
        value = document.get(field)
        if isinstance(value, str) and value.strip():
            return value[:limit]

    path_value = document.get("txt_file")
    if not path_value:
        return ""
    try:
        return Path(str(path_value)).read_text(encoding="utf-8")[:limit]
    except (OSError, UnicodeError):
        return ""


def _sentences(text: str) -> list[str]:
    if not text.strip():
        return []
    return [
        re.sub(r"\s+", " ", sentence).strip()
        for sentence in SENTENCE_BOUNDARY.split(text)
        if sentence.strip()
    ]


def _content_words(value: str) -> list[str]:
    return [
        word.lower()
        for word in WORD_PATTERN.findall(value)
        if word.lower() not in STOP_WORDS
    ]


def _trim_words(value: str, max_words: int) -> str:
    words = value.split()
    if len(words) <= max_words:
        return value
    return " ".join(words[:max_words]).rstrip(" ,;:") + "…"


def summarize_text(
    text: str,
    *,
    title: str = "",
    sentence_count: int = 3,
    max_words: int = 100,
) -> str:
    """Select representative source sentences and return them in source order."""
    if sentence_count < 1:
        raise ValueError("sentence_count must be at least 1")
    if max_words < 20:
        raise ValueError("max_words must be at least 20")

    sentences = _sentences(text)
    if not sentences:
        return ""

    candidates: list[tuple[int, str, list[str]]] = []
    seen_sentences: set[str] = set()
    for index, sentence in enumerate(sentences):
        words = sentence.split()
        content_words = _content_words(sentence)
        fingerprint = re.sub(r"\W+", " ", sentence).strip().lower()
        looks_like_prose = bool(re.search(r"[.!?][\"')\]]?$", sentence)) or len(words) >= 18
        if (
            7 <= len(words) <= 80
            and len(content_words) >= 4
            and looks_like_prose
            and not BOILERPLATE_PATTERN.search(sentence)
            and fingerprint not in seen_sentences
        ):
            candidates.append((index, sentence, content_words))
            seen_sentences.add(fingerprint)

    if not candidates:
        fallback = next(
            (
                sentence
                for sentence in sentences
                if len(sentence.split()) >= 7
                and not BOILERPLATE_PATTERN.search(sentence)
            ),
            sentences[0],
        )
        return _trim_words(fallback, max_words)

    frequencies = Counter(
        word for _, _, content_words in candidates for word in content_words
    )
    maximum_frequency = max(frequencies.values(), default=1)
    title_words = set(_content_words(title))

    ranked: list[tuple[float, int, str]] = []
    for index, sentence, content_words in candidates:
        unique_words = set(content_words)
        frequency_score = sum(
            frequencies[word] / maximum_frequency for word in unique_words
        ) / math.sqrt(len(content_words))
        title_score = 0.18 * len(unique_words & title_words)
        position_score = 0.35 / (1 + index * 0.04)
        ranked.append((frequency_score + title_score + position_score, index, sentence))

    selected = sorted(ranked, reverse=True)[:sentence_count]
    selected.sort(key=lambda item: item[1])
    summary = " ".join(sentence for _, _, sentence in selected)
    return _trim_words(summary, max_words)


def summarize_document(
    document: dict[str, Any],
    *,
    sentence_count: int = 3,
    max_words: int = 100,
) -> dict[str, Any]:
    result = dict(document)
    text = _read_text(document)
    if not text:
        result.update(
            {
                "summary": "",
                "summary_method": SUMMARY_METHOD,
                "summary_status": "skipped: no extracted text",
            }
        )
        return result

    summary = summarize_text(
        text,
        title=str(document.get("title") or ""),
        sentence_count=sentence_count,
        max_words=max_words,
    )
    result.update(
        {
            "summary": summary,
            "summary_method": SUMMARY_METHOD,
            "summary_status": "success" if summary else "empty",
        }
    )
    return result


def summarize_documents(
    documents: list[dict[str, Any]],
    *,
    sentence_count: int = 3,
    max_words: int = 100,
) -> list[dict[str, Any]]:
    return [
        summarize_document(
            document,
            sentence_count=sentence_count,
            max_words=max_words,
        )
        for document in documents
    ]
