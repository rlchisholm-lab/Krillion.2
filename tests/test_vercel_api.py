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

    def test_api_explains_missing_database_configuration(self):
        from fastapi import HTTPException
        from backend.python.app import health

        with patch.dict(os.environ, {"DATABASE_URL": ""}):
            with self.assertRaises(HTTPException) as error:
                health()
        self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(
            error.exception.detail,
            "Set DATABASE_URL to a managed PostgreSQL database for Vercel.",
        )


if __name__ == "__main__":
    unittest.main()
