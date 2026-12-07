import os
import importlib.util
import unittest
from unittest.mock import patch


@unittest.skipUnless(
    importlib.util.find_spec("fastapi") and importlib.util.find_spec("psycopg"),
    "Install the Vercel runtime dependencies to run these checks.",
)
class VercelEntrypointTests(unittest.TestCase):
    def test_static_game_page_is_served(self):
        from backend.python.app import home

        page = home()
        self.assertEqual(page.path.name, "index.html")

    def test_health_reports_database_free_solo_mode(self):
        from backend.python.app import health

        with patch.dict(os.environ, {"DATABASE_URL": ""}):
            self.assertEqual(
                health(),
                {
                    "ok": True,
                    "database": "not_configured",
                    "multiplayer": "disabled",
                },
            )

    def test_solo_scoring_works_without_database(self):
        from backend.python.app import score_solo

        payload = {
            "prompt": "a pasta dish",
            "answer": "spaghetti",
            "lists": [["spaghetti"], [], [], [], [], []],
        }
        with patch.dict(os.environ, {"DATABASE_URL": ""}):
            result = score_solo(payload)
        self.assertEqual(result["tier"], "Plankton")
        self.assertEqual(result["points"], 10)
        self.assertFalse(result["review_saved"])

    def test_typo_suggestion_works_without_database(self):
        from backend.python.app import score_solo

        payload = {
            "prompt": "a pasta dish",
            "answer": "spagheti",
            "lists": [["spaghetti"], [], [], [], [], []],
        }
        with patch.dict(os.environ, {"DATABASE_URL": ""}):
            result = score_solo(payload)
        self.assertEqual(result, {"suggestion": "spaghetti"})

    def test_unknown_answer_is_rejected_without_database(self):
        from backend.python.app import score_solo

        for answer in ("China", "hi"):
            payload = {
                "prompt": "a pasta dish",
                "answer": answer,
                "lists": [["spaghetti"], [], [], [], [], []],
            }
            with patch.dict(os.environ, {"DATABASE_URL": ""}):
                result = score_solo(payload)
            self.assertTrue(result["invalid_answer"])
            self.assertEqual(result["points"], 0)
            self.assertFalse(result["review_saved"])

    def test_online_rooms_still_require_database(self):
        from fastapi import HTTPException
        from backend.python.app import create_room

        payload = {
            "name": "Diver",
            "questions": [{"prompt": "a pasta dish", "lists": [[], [], [], [], [], []]}],
        }
        with patch.dict(os.environ, {"DATABASE_URL": ""}):
            with self.assertRaises(HTTPException) as error:
                create_room(payload)
        self.assertEqual(error.exception.status_code, 503)
        self.assertIn("DATABASE_URL", error.exception.detail)


if __name__ == "__main__":
    unittest.main()
