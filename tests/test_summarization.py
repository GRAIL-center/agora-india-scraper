import csv
import tempfile
import unittest
from pathlib import Path

from run import _write_csv
from scrapers.summarization import SUMMARY_METHOD, summarize_document, summarize_text


class SummaryTests(unittest.TestCase):
    def test_creates_short_extractive_summary(self):
        text = (
            "The ministry published a national artificial intelligence framework for public agencies. "
            "The framework requires agencies to assess risks before deploying artificial intelligence systems. "
            "It also establishes transparency reports and regular independent audits for those systems. "
            "An appendix lists the members who attended each consultation meeting."
        )

        summary = summarize_text(
            text,
            title="National Artificial Intelligence Framework",
            sentence_count=2,
            max_words=40,
        )

        self.assertTrue(summary)
        self.assertLessEqual(len(summary.split()), 40)
        self.assertLessEqual(summary.count(".") + summary.count("…"), 2)
        self.assertIn("artificial intelligence", summary.lower())

    def test_reads_extracted_text_and_adds_summary_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            text_path = Path(directory) / "policy.txt"
            text_path.write_text(
                "This policy governs artificial intelligence systems used by agencies. "
                "Agencies must document risks and publish annual audit results.",
                encoding="utf-8",
            )
            result = summarize_document(
                {"title": "AI Policy", "txt_file": str(text_path)},
                sentence_count=2,
                max_words=50,
            )

        self.assertEqual(result["summary_status"], "success")
        self.assertEqual(result["summary_method"], SUMMARY_METHOD)
        self.assertIn("artificial intelligence", result["summary"].lower())

    def test_missing_text_is_reported_without_stopping_pipeline(self):
        result = summarize_document({"title": "Missing file"})

        self.assertEqual(result["summary"], "")
        self.assertEqual(result["summary_status"], "skipped: no extracted text")

    def test_summary_is_written_to_spreadsheet_ready_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "output.csv"
            _write_csv(
                [
                    {
                        "title": "AI Policy",
                        "summary": "A short policy summary.",
                        "summary_method": SUMMARY_METHOD,
                        "summary_status": "success",
                    }
                ],
                csv_path,
            )
            with csv_path.open(newline="", encoding="utf-8") as source:
                row = next(csv.DictReader(source))

        self.assertEqual(row["summary"], "A short policy summary.")
        self.assertEqual(row["summary_status"], "success")


if __name__ == "__main__":
    unittest.main()
