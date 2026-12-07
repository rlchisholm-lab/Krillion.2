import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from backend.python.scoring import import_wikipedia_category, score_answer
from backend.python.wikipedia import fetch_category_pageviews


class WikipediaImportTests(unittest.TestCase):
    def test_category_fetch_sums_recent_pageviews(self):
        responses = [
            {"query": {"categorymembers": [{"title": "Ravioli"}]}},
            {"items": [{"views": 12}, {"views": 8}]},
        ]

        class FakeResponse:
            def __init__(self, value):
                self.value = value

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self):
                return json.dumps(self.value).encode()

        with patch(
            "backend.python.wikipedia.urlopen",
            side_effect=[FakeResponse(value) for value in responses],
        ) as open_url:
            self.assertEqual(fetch_category_pageviews("Pasta dishes"), [("Ravioli", 20)])
        category_url = open_url.call_args_list[0].args[0].full_url
        self.assertEqual(
            parse_qs(urlparse(category_url).query)["cmtitle"],
            ["Category:Pasta_dishes"],
        )
        self.assertIn("/Ravioli/daily/", open_url.call_args_list[1].args[0].full_url)

    def test_imported_pageviews_drive_common_and_rare_rarity(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            database = Path(temporary_directory) / "test.sqlite3"
            with patch(
                "backend.python.scoring.fetch_category_pageviews",
                return_value=[("Ravioli", 1000), ("Busiate", 10)],
            ):
                imported = import_wikipedia_category(
                    database, "a pasta dish", "Pasta dishes"
                )

            self.assertEqual(imported, 2)
            common = score_answer(
                database, "a pasta dish", "Ravioli", [[] for _ in range(6)]
            )
            rare = score_answer(
                database, "a pasta dish", "Busiate", [[] for _ in range(6)]
            )
            self.assertEqual(common["tier"], "Plankton")
            self.assertEqual(rare["tier"], "One in a Krillion")
            self.assertIn("Wikipedia pageviews", rare["source"])

    def test_invalid_category_or_limit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "category name"):
            fetch_category_pageviews(" ")
        with self.assertRaisesRegex(ValueError, "between 1 and 1000"):
            fetch_category_pageviews("Pasta dishes", 0)


if __name__ == "__main__":
    unittest.main()
