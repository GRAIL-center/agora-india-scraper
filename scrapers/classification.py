"""Conservative, provisional AGORA scope classification.

AGORA's published screening guidance treats scope as a human judgment: a
document should directly and substantively address the development,
deployment, or use of AI.  This module supplies an auditable first-pass triage
signal; it does not replace screening against the authoritative document.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable, Literal


ClassificationInput = Literal["auto", "text", "summary"]

METADATA_FIELDS = (
    "title",
    "author",
    "source",
    "publisher",
    "division",
    "document_type",
)
DEFAULT_SUMMARY_FIELDS = (
    "summary",
    "short_summary",
    "long_summary",
    "description",
    "additional_information",
)

AI_PATTERNS = {
    "artificial intelligence": re.compile(r"\bartificial intelligence\b", re.I),
    "AI": re.compile(r"\bAI\b", re.I),
    "machine learning": re.compile(r"\bmachine learning\b", re.I),
    "deep learning": re.compile(r"\bdeep learning\b", re.I),
    "generative AI": re.compile(r"\bgenerative (?:AI|artificial intelligence)\b", re.I),
    "large language model": re.compile(r"\b(?:large language models?|LLMs?)\b", re.I),
    "neural network": re.compile(r"\bneural networks?\b", re.I),
    "algorithmic decision-making": re.compile(
        r"\balgorithmic(?:ally)?[- ](?:decision|decision-making|decision making)\b",
        re.I,
    ),
    "automated decision-making": re.compile(
        r"\bautomat(?:ed|ic)[- ](?:decision|decision-making|decision making)\b",
        re.I,
    ),
    "autonomous system": re.compile(r"\bautonomous (?:systems?|vehicles?|weapons?)\b", re.I),
    "facial recognition": re.compile(r"\b(?:facial|face) recognition\b", re.I),
    "computer vision": re.compile(r"\bcomputer vision\b", re.I),
    "natural language processing": re.compile(r"\bnatural language processing\b", re.I),
    "synthetic media": re.compile(r"\b(?:synthetic media|deepfakes?)\b", re.I),
}

# The AGORA guide says that broad concepts do not qualify without another
# indication that AI itself is at issue.  These signals therefore trigger
# review, rather than an automatic in-scope result.
AMBIGUOUS_AI_PATTERNS = {
    "algorithm": re.compile(r"\balgorithms?\b", re.I),
    "automation": re.compile(r"\bautomat(?:ion|ed|ic)\b", re.I),
    "data science": re.compile(r"\bdata science\b", re.I),
    "emerging technology": re.compile(r"\bemerging technolog(?:y|ies)\b", re.I),
}

GOVERNANCE_PATTERNS = {
    "binding or directive language": re.compile(
        r"\b(?:shall|must|required?|prohibit(?:s|ed)?|directs?|mandates?)\b", re.I
    ),
    "law or regulation": re.compile(
        r"\b(?:acts?|bills?|laws?|rules?|regulations?|notifications?|orders?|directions?|circulars?)\b",
        re.I,
    ),
    "policy or guidance": re.compile(
        r"\b(?:polic(?:y|ies)|guidelines?|frameworks?|strateg(?:y|ies)|standards?|codes? of practice|principles?)\b",
        re.I,
    ),
    "governance action": re.compile(
        r"\b(?:govern(?:s|ed|ance)?|regulat(?:e|es|ed|ion)|implement(?:s|ed|ation)?|adopt(?:s|ed|ion)?|establish(?:es|ed)?|oversight|audit(?:s|ed|ing)?|impact assessments?|transparen(?:cy|t)|procurement)\b",
        re.I,
    ),
}


def _join_values(document: dict[str, Any], fields: Iterable[str]) -> str:
    return "\n".join(
        str(document.get(field) or "").strip()
        for field in fields
        if str(document.get(field) or "").strip()
    )


def _read_document_text(document: dict[str, Any], limit: int = 500_000) -> str:
    """Read inline or extracted text without making network requests."""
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


def _read_summary(document: dict[str, Any], summary_field: str) -> str:
    fields = tuple(dict.fromkeys((summary_field, *DEFAULT_SUMMARY_FIELDS)))
    return _join_values(document, fields)


def _matched_labels(text: str, patterns: dict[str, re.Pattern[str]]) -> list[str]:
    return [label for label, pattern in patterns.items() if pattern.search(text)]


def _match_count(text: str, patterns: dict[str, re.Pattern[str]]) -> int:
    return sum(len(pattern.findall(text)) for pattern in patterns.values())


def _ai_and_governance_are_nearby(text: str, radius: int = 300) -> bool:
    """Return true when an AI term and governance language share a local window."""
    for ai_pattern in AI_PATTERNS.values():
        for match in ai_pattern.finditer(text):
            start = max(0, match.start() - radius)
            end = min(len(text), match.end() + radius)
            window = text[start:end]
            if any(pattern.search(window) for pattern in GOVERNANCE_PATTERNS.values()):
                return True
    return False


def _select_evidence(
    document: dict[str, Any],
    input_mode: ClassificationInput,
    summary_field: str,
) -> tuple[str, str]:
    if input_mode in {"auto", "text"}:
        text = _read_document_text(document)
        if text:
            return text, "metadata_plus_text"
    if input_mode in {"auto", "summary"}:
        summary = _read_summary(document, summary_field)
        if summary:
            return summary, "metadata_plus_summary"
    return "", "metadata_only"


def classify_document(
    document: dict[str, Any],
    *,
    input_mode: ClassificationInput = "auto",
    summary_field: str = "summary",
) -> dict[str, Any]:
    """Add a provisional AGORA scope decision and its supporting signals.

    ``auto`` prefers authoritative full text, then falls back to a supplied
    summary.  ``text`` and ``summary`` make the comparison mode explicit.  If
    the selected evidence is missing, classification uses metadata only.
    """
    if input_mode not in {"auto", "text", "summary"}:
        raise ValueError(f"unsupported classification input: {input_mode}")

    result = dict(document)
    metadata = _join_values(document, METADATA_FIELDS)
    evidence, basis = _select_evidence(document, input_mode, summary_field)
    combined = "\n".join(value for value in (metadata, evidence) if value)

    ai_labels = _matched_labels(combined, AI_PATTERNS)
    ambiguous_labels = _matched_labels(combined, AMBIGUOUS_AI_PATTERNS)
    governance_labels = _matched_labels(combined, GOVERNANCE_PATTERNS)
    evidence_ai_labels = _matched_labels(evidence, AI_PATTERNS)
    evidence_ambiguous_labels = _matched_labels(evidence, AMBIGUOUS_AI_PATTERNS)
    evidence_governance_labels = _matched_labels(evidence, GOVERNANCE_PATTERNS)
    evidence_ai_count = _match_count(evidence, AI_PATTERNS) if evidence else 0
    local_governance_context = _ai_and_governance_are_nearby(evidence)

    if basis == "metadata_only":
        decision = "needs_review"
        confidence = 0.40 if ai_labels or ambiguous_labels else 0.25
        reason = (
            "AI-relevant metadata is present, but text or a summary is needed to assess "
            "whether the document directly and substantively addresses AI."
            if ai_labels or ambiguous_labels
            else "Metadata alone contains no clear AI signal; inspect the document before excluding it."
        )
    elif evidence_ai_labels and evidence_governance_labels and (
        basis == "metadata_plus_summary"
        or evidence_ai_count >= 2
        or local_governance_context
    ):
        decision = "provisional_in_scope"
        confidence = 0.82 if basis == "metadata_plus_text" else 0.70
        reason = (
            "The available evidence directly connects AI with governance or operative language."
        )
    elif not evidence_ai_labels and evidence_ambiguous_labels:
        decision = "needs_review"
        confidence = 0.45
        reason = (
            "Only broad or ambiguous AI-adjacent language was found; AGORA requires another "
            "indication that AI itself is at issue."
        )
    elif not ai_labels and not ambiguous_labels:
        decision = "provisional_out_of_scope"
        confidence = 0.76 if basis == "metadata_plus_text" else 0.66
        reason = "No clear AI signal was found in the metadata or selected evidence."
    else:
        decision = "needs_review"
        confidence = 0.50
        reason = (
            "AI is mentioned, but the available evidence does not clearly show substantive "
            "governance or operative content."
        )

    result.update(
        {
            "agora_scope_decision": decision,
            "agora_classification_basis": basis,
            "agora_classification_confidence": confidence,
            "agora_classification_reason": reason,
            "agora_matched_ai_terms": ai_labels,
            "agora_matched_governance_terms": governance_labels,
            "agora_manual_review_required": True,
        }
    )
    return result


def classify_documents(
    documents: list[dict[str, Any]],
    *,
    input_mode: ClassificationInput = "auto",
    summary_field: str = "summary",
) -> list[dict[str, Any]]:
    return [
        classify_document(
            document,
            input_mode=input_mode,
            summary_field=summary_field,
        )
        for document in documents
    ]
