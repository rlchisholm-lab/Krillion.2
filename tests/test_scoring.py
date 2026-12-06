import tempfile
import unittest
from pathlib import Path

from backend.python.scoring import (
    import_frequency_file,
    list_reviews,
    resolve_review,
    score_answer,
)


class ScoringDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "test.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_imported_frequency_counts_determine_mechanical_rarity(self):
        question = {
            "prompt": "a test item",
            "lists": [["common", "rare"], [], [], [], [], []],
        }
        source = Path(self.temp_dir.name) / "counts.tsv"
        source.write_text(
            "prompt\tanswer\toccurrences\tsource\n"
            "a test item\tcommon\t100\ttest corpus\n"
            "a test item\trare\t1\ttest corpus\n",
            encoding="utf-8",
        )
        self.assertEqual(import_frequency_file(self.database, source), 2)

        common = score_answer(
            self.database, question["prompt"], "common", question["lists"]
        )
        rare = score_answer(
            self.database, question["prompt"], "rare", question["lists"]
        )
        self.assertEqual(common["tier"], "Plankton")
        self.assertEqual(rare["tier"], "One in a Krillion")
        self.assertIn("test corpus", rare["source"])

    def test_unknown_answer_waits_for_manual_review(self):
        lists = [["known answer"], [], [], [], [], []]
        result = score_answer(
            self.database, "a review prompt", "new answer", lists, "hybrid"
        )
        self.assertTrue(result["review_required"])
        self.assertEqual(result["tier"], "Schooler")
        queued = list_reviews(self.database)
        self.assertEqual(len(queued), 1)

        resolve_review(self.database, queued[0]["id"], "Abyssal")
        self.assertEqual(list_reviews(self.database), [])
        rescored = score_answer(
            self.database, "a review prompt", "new answer", lists, "frequency"
        )
        self.assertEqual(rescored["tier"], "Abyssal")
        self.assertFalse(rescored["review_required"])


if __name__ == "__main__":
    unittest.main()
