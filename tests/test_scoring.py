import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.python.scoring import (
    connect,
    import_frequency_file,
    list_reviews,
    prompt_deck_from_database,
    prompt_from_database,
    resolve_review,
    score_answer,
)


class ScoringDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "test.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_database_seeds_all_game_prompt_decks_and_answer_references(self):
        archive = prompt_deck_from_database(self.database, "unlimited")
        nba = prompt_deck_from_database(self.database, "nba")
        worldcup = prompt_deck_from_database(self.database, "worldcup")
        self.assertEqual(len(archive), 44)
        self.assertEqual(len(nba), 7)
        self.assertEqual(len(worldcup), 7)
        self.assertEqual(len({question["prompt"] for question in archive}), 44)
        self.assertTrue(
            all(
                len(question["lists"]) == 6
                for question in archive + nba + worldcup
            )
        )

        breakfast = prompt_from_database(self.database, "a breakfast food")
        if breakfast is None:
            self.fail("Breakfast prompt was not seeded.")
        self.assertIn("eggs benedict", breakfast["lists"][1])
        connection = connect(self.database)
        try:
            count = connection.execute("SELECT COUNT(*) FROM game_prompt").fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(count, 58)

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

    def test_unknown_answers_are_rejected_without_points_or_review(self):
        lists = [["spaghetti"], [], [], [], [], []]
        for answer in ("China", "hi"):
            result = score_answer(
                self.database, "a pasta dish", answer, lists, "hybrid"
            )
            self.assertTrue(result["invalid_answer"])
            self.assertEqual(result["points"], 0)
        self.assertEqual(list_reviews(self.database), [])

    def test_hybrid_known_answer_waits_for_manual_review(self):
        lists = [["known answer"], [], [], [], [], []]
        result = score_answer(
            self.database, "a review prompt", "known answer", lists, "hybrid"
        )
        self.assertTrue(result["review_required"])
        self.assertEqual(result["tier"], "Plankton")
        queued = list_reviews(self.database)
        self.assertEqual(len(queued), 1)

        resolve_review(self.database, queued[0]["id"], "Abyssal")
        self.assertEqual(list_reviews(self.database), [])
        rescored = score_answer(
            self.database, "a review prompt", "known answer", lists, "frequency"
        )
        self.assertEqual(rescored["tier"], "Abyssal")
        self.assertFalse(rescored["review_required"])

    def test_longer_typos_get_a_generous_unique_correction(self):
        lists = [["ravioli"], [], [], [], [], []]
        result = score_answer(
            self.database, "a pasta dish", "ravilooli", lists
        )
        self.assertEqual(result, {"suggestion": "ravioli"})

    def test_eggs_benedict_typo_suggests_the_curated_answer(self):
        lists = [[], ["eggs benedict"], [], [], [], []]
        result = score_answer(
            self.database, "a breakfast food", "eggs benadict", lists
        )
        self.assertEqual(result, {"suggestion": "eggs benedict"})

    def test_exact_known_answer_is_not_replaced_by_a_typo_suggestion(self):
        with patch(
            "backend.python.scoring.suggest_answer", return_value="wrong answer"
        ) as suggestion:
            result = score_answer(
                self.database,
                "a breakfast food",
                "eggs benedict",
                [[] for _ in range(6)],
            )
        suggestion.assert_not_called()
        self.assertIn("points", result)

    def test_frequency_articles_are_autocorrect_candidates(self):
        source = Path(self.temp_dir.name) / "counts.tsv"
        source.write_text(
            "prompt\tanswer\toccurrences\tsource\n"
            "a pasta dish\tRavioli\t100\tWikipedia\n",
            encoding="utf-8",
        )
        import_frequency_file(self.database, source)
        result = score_answer(
            self.database, "a pasta dish", "ravilooli", [[] for _ in range(6)]
        )
        self.assertEqual(result, {"suggestion": "Ravioli"})


if __name__ == "__main__":
    unittest.main()
