import json
import threading
import tempfile
import unittest
import urllib.error
import urllib.request
from functools import partial
from pathlib import Path

import backend.python.server as server
from backend.python.server import GameHandler, GameServer


class LanRoomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        server.DATABASE = Path(cls.temp_dir.name) / "test.sqlite3"
        handler = partial(GameHandler, directory=".")
        cls.server = GameServer(("127.0.0.1", 0), handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.temp_dir.cleanup()

    def request(self, path, payload=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            headers={"Content-Type": "application/json"} if data else {},
        )
        try:
            response = urllib.request.urlopen(request, timeout=2)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read())

    def test_health_checks_and_initializes_local_database(self):
        status, result = self.request("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(
            result,
            {"ok": True, "database": "connected", "multiplayer": "lan"},
        )
        self.assertTrue(server.DATABASE.exists())

    def test_unknown_api_route_returns_json_error(self):
        status, result = self.request("/api/unknown")
        self.assertEqual(status, 404)
        self.assertEqual(result, {"error": "Unknown API endpoint."})

    def test_room_lobby_scoring_and_round_advance(self):
        question = {
            "prompt": "a pasta dish",
            "lists": [
                ["spaghetti"],
                ["carbonara"],
                ["cacio e pepe"],
                ["pizzoccheri"],
                ["pasta alla norcina"],
                ["su filindeu"],
            ],
        }
        status, created = self.request(
            "/api/rooms",
            {"name": "Host", "questions": [question]},
        )
        self.assertEqual(status, 201)
        code = created["room"]["code"]
        host_id = created["player_id"]

        status, error = self.request(
            f"/api/rooms/{code}/start",
            {"player_id": host_id},
        )
        self.assertEqual(status, 409)
        self.assertIn("second player", error["error"])

        status, joined = self.request(
            f"/api/rooms/{code}/join",
            {"name": "Guest"},
        )
        self.assertEqual(status, 201)
        guest_id = joined["player_id"]
        status, started = self.request(
            f"/api/rooms/{code}/start",
            {"player_id": host_id},
        )
        self.assertEqual(status, 200)
        self.assertEqual(started["room"]["phase"], "question")

        _, waiting = self.request(
            f"/api/rooms/{code}/answer",
            {"player_id": host_id, "answer": "spaghetti"},
        )
        self.assertEqual(waiting["room"]["phase"], "question")
        _, revealed = self.request(
            f"/api/rooms/{code}/answer",
            {"player_id": guest_id, "answer": "su filindeu"},
        )
        room = revealed["room"]
        self.assertEqual(room["phase"], "reveal")
        self.assertEqual(
            {answer["name"]: answer["points"] for answer in room["answers"]},
            {"Host": 10, "Guest": 100},
        )

        status, next_round = self.request(
            f"/api/rooms/{code}/next",
            {"player_id": host_id},
        )
        self.assertEqual(status, 200)
        self.assertEqual(next_round["room"]["round"], 1)
        self.assertEqual(next_round["room"]["phase"], "question")

    def test_answer_rejected_before_start(self):
        question = {
            "prompt": "a fish",
            "lists": [[], [], [], [], [], []],
        }
        _, created = self.request(
            "/api/rooms",
            {"name": "Host", "questions": [question]},
        )
        code = created["room"]["code"]
        status, error = self.request(
            f"/api/rooms/{code}/answer",
            {"player_id": created["player_id"], "answer": "salmon"},
        )
        self.assertEqual(status, 409)
        self.assertIn("not accepting", error["error"])

    def test_room_snapshot_get_endpoint_is_not_treated_as_unknown_api(self):
        question = {"prompt": "a fish", "lists": [[], [], [], [], [], []]}
        _, created = self.request(
            "/api/rooms", {"name": "Host", "questions": [question]}
        )
        code = created["room"]["code"]
        status, room = self.request(
            f"/api/rooms/{code}?player_id={created['player_id']}"
        )
        self.assertEqual(status, 200)
        self.assertEqual(room["code"], code)

    def test_solo_endpoint_suggests_correction_and_scores_confirmed_answer(self):
        payload = {
            "prompt": "a typo test",
            "lists": [["spaghetti"], [], [], [], [], []],
            "scoring_mode": "frequency",
            "answer": "spagheti",
        }
        status, suggestion = self.request("/api/score", payload)
        self.assertEqual(status, 200)
        self.assertEqual(suggestion["suggestion"], "spaghetti")

        payload["answer"] = "spaghetti"
        payload["accept_uncorrected"] = True
        status, result = self.request("/api/score", payload)
        self.assertEqual(status, 200)
        self.assertEqual(result["tier"], "Plankton")
        self.assertFalse(result["review_required"])

    def test_solo_unknown_answer_is_rejected_without_points(self):
        status, result = self.request(
            "/api/score",
            {
                "prompt": "a review test",
                "lists": [["known"], [], [], [], [], []],
                "scoring_mode": "hybrid",
                "answer": "unlisted answer",
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(result["invalid_answer"])
        self.assertEqual(result["points"], 0)

    def test_invalid_multiplayer_answer_does_not_lock_player(self):
        question = {
            "prompt": "a pasta dish",
            "lists": [["spaghetti"], [], [], [], [], []],
        }
        _, created = self.request(
            "/api/rooms",
            {"name": "Host", "questions": [question]},
        )
        code = created["room"]["code"]
        host_id = created["player_id"]
        _, joined = self.request(
            f"/api/rooms/{code}/join",
            {"name": "Guest"},
        )
        self.request(f"/api/rooms/{code}/start", {"player_id": host_id})

        status, rejected = self.request(
            f"/api/rooms/{code}/answer",
            {"player_id": host_id, "answer": "China"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(rejected["invalid_answer"])

        status, accepted = self.request(
            f"/api/rooms/{code}/answer",
            {"player_id": host_id, "answer": "spaghetti"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(accepted["room"]["you_answered"])


if __name__ == "__main__":
    unittest.main()
