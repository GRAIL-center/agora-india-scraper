import unittest

from scrapers.common import is_ai_relevant
from scrapers.enrichment import clean_extracted_text
from scrapers.meity import parse_meity_response
from scrapers.niti import parse_niti_reports


class RelevanceTests(unittest.TestCase):
    def test_ai_word_boundary_avoids_air_false_positive(self):
        self.assertFalse(is_ai_relevant("Historical ambient air quality report"))
        self.assertTrue(is_ai_relevant("Roadmap for jobs in the AI economy"))
        self.assertTrue(is_ai_relevant("National Strategy for Artificial Intelligence"))


class MeityParserTests(unittest.TestCase):
    def test_flattens_grouped_files_and_keeps_metadata(self):
        payload = {
            "posts": [
                {
                    "ID": 1,
                    "post_slug": "committee-report",
                    "post_title": "AI committee reports",
                    "acf_data": {
                        "title": "Artificial Intelligence Committee Reports",
                        "year": "2019",
                        "report_category": "Emerging Technologies",
                        "file": [
                            {
                                "title": "Report A on Artificial Intelligence",
                                "file_year": "2019",
                                "language": ["English"],
                                "pdf": {"url": "https://example.gov/a.pdf"},
                            },
                            {
                                "title": "Unrelated electronics report",
                                "file_year": "2019",
                                "pdf": {"url": "https://example.gov/b.pdf"},
                            },
                        ],
                    },
                }
            ]
        }
        documents = parse_meity_response(payload, "Report")
        # The containing CMS record is AI-specific, so both member files are
        # intentionally retained even when a child title omits the keyword.
        self.assertEqual(len(documents), 2)
        self.assertEqual(documents[0]["file_url"], "https://example.gov/a.pdf")
        self.assertEqual(documents[0]["published_date"], "2019")
        self.assertEqual(documents[0]["division"], "Emerging Technologies")


class NitiParserTests(unittest.TestCase):
    def test_extracts_report_table_row(self):
        html = """
        <table><tbody>
          <tr><td>1</td><td>National Strategy for Artificial Intelligence</td>
          <td>June, 2018</td><td>Science &amp; Technology</td>
          <td><a href="/files/strategy.pdf">Download</a></td></tr>
          <tr><td>2</td><td>Ambient Air Quality</td><td>2024</td><td>Energy</td>
          <td><a href="/files/air.pdf">Download</a></td></tr>
        </tbody></table>
        """
        documents = parse_niti_reports(html)
        self.assertEqual(len(documents), 1)
        self.assertEqual(documents[0]["published_date"], "June, 2018")
        self.assertEqual(documents[0]["division"], "Science & Technology")
        self.assertEqual(documents[0]["file_url"], "https://www.niti.gov.in/files/strategy.pdf")


class TextCleaningTests(unittest.TestCase):
    def test_repairs_wrapped_hyphen_and_whitespace(self):
        raw = "Artificial intel-\nligence   policy\n\n\nNext paragraph"
        self.assertEqual(
            clean_extracted_text(raw),
            "Artificial intelligence policy\n\nNext paragraph",
        )


if __name__ == "__main__":
    unittest.main()
