import tempfile
import unittest
from pathlib import Path

from scrapers.classification import classify_document


class ClassificationTests(unittest.TestCase):
    def test_metadata_plus_text_can_flag_provisional_in_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            text_path = Path(directory) / "policy.txt"
            text_path.write_text(
                "The Ministry shall establish standards for artificial intelligence "
                "systems. Providers of AI systems must conduct risk assessments.",
                encoding="utf-8",
            )
            result = classify_document(
                {
                    "title": "AI Safety Requirements",
                    "document_type": "Policy statement",
                    "txt_file": str(text_path),
                }
            )

        self.assertEqual(result["agora_classification_basis"], "metadata_plus_text")
        self.assertEqual(result["agora_scope_decision"], "provisional_in_scope")
        self.assertTrue(result["agora_manual_review_required"])

    def test_metadata_plus_summary_is_supported(self):
        result = classify_document(
            {
                "title": "Responsible AI Guidelines",
                "document_type": "Policy statement",
                "summary": (
                    "The guidelines require developers of artificial intelligence "
                    "systems to complete impact assessments."
                ),
            },
            input_mode="summary",
        )

        self.assertEqual(result["agora_classification_basis"], "metadata_plus_summary")
        self.assertEqual(result["agora_scope_decision"], "provisional_in_scope")
        self.assertLess(result["agora_classification_confidence"], 0.8)

    def test_auto_prefers_text_to_summary(self):
        result = classify_document(
            {
                "title": "AI Governance",
                "text": "This rule requires audits of artificial intelligence systems.",
                "summary": "A summary is also available.",
            }
        )
        self.assertEqual(result["agora_classification_basis"], "metadata_plus_text")

    def test_broad_adjacent_term_requires_review(self):
        result = classify_document(
            {
                "title": "Emerging Technologies Strategy",
                "summary": "The government will study data science and automation.",
            },
            input_mode="summary",
        )
        self.assertEqual(result["agora_scope_decision"], "needs_review")

    def test_no_ai_signal_is_provisionally_out_of_scope(self):
        result = classify_document(
            {
                "title": "Broadband Infrastructure Report",
                "summary": "The report describes rural broadband deployment targets.",
            },
            input_mode="summary",
        )
        self.assertEqual(result["agora_scope_decision"], "provisional_out_of_scope")

    def test_contextual_ai_mention_without_governance_needs_review(self):
        result = classify_document(
            {
                "title": "Technology Update",
                "summary": "Artificial intelligence is growing rapidly across the economy.",
            },
            input_mode="summary",
        )
        self.assertEqual(result["agora_scope_decision"], "needs_review")

    def test_metadata_only_never_makes_final_scope_call(self):
        result = classify_document(
            {
                "title": "National Artificial Intelligence Policy",
                "document_type": "Policy statement",
            }
        )
        self.assertEqual(result["agora_classification_basis"], "metadata_only")
        self.assertEqual(result["agora_scope_decision"], "needs_review")


if __name__ == "__main__":
    unittest.main()
