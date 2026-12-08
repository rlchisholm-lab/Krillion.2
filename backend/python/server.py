#!/usr/bin/env python3
"""Small standard-library HTTP server for the Krillion LAN game."""

from __future__ import annotations

import argparse
import json
import re
import secrets
import sqlite3
import string
import time
from contextlib import closing
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .game import (
    ApiError,
    ROOMS,
    ROOM_LOCK,
    clean_name,
    room_snapshot,
)
from .scoring import (
    DATABASE,
    connect,
    prompt_deck_from_database,
    prompt_from_database,
    score_answer as score_from_database,
)


ROOT = Path(__file__).resolve().parents[2]
ROOM_CODE_ALPHABET = string.ascii_uppercase + "23456789"
class GameHandler(SimpleHTTPRequestHandler):
    server_version = "KrillionLAN/1.0"
    max_body_size = 128_000

    def translate_path(self, path: str) -> str:
        requested = urlparse(path).path.lstrip("/")
        if requested in ("", "index.html"):
            return str(ROOT / "index.html")
        if requested in ("TERMS.md", "CODE_OF_CONDUCT.md"):
            return str(ROOT / requested)
        return str(ROOT / "__krillion_not_found__")

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            try:
                with closing(connect(DATABASE)) as connection:
                    connection.execute("SELECT 1")
            except (OSError, ValueError, sqlite3.Error) as error:
                print(f"Local game data error: {error}")
                self.send_json(
                    503,
                    {
                        "ok": False,
                        "database": "unavailable",
                        "multiplayer": "lan",
                    },
                )
                return
            self.send_json(
                200,
                {"ok": True, "database": "connected", "multiplayer": "lan"},
            )
            return
        if parsed.path == "/api/prompts":
            mode = parse_qs(parsed.query).get("mode", ["unlimited"])[0]
            if mode not in ("unlimited", "nba", "worldcup"):
                self.send_json(
                    400,
                    {"error": "Choose unlimited, nba, or worldcup mode."},
                )
                return
            try:
                questions = prompt_deck_from_database(DATABASE, mode)
            except (OSError, ValueError, sqlite3.Error) as error:
                print(f"Prompt database error: {error}")
                self.send_json(
                    500,
                    {"error": "The prompt database is unavailable."},
                )
                return
            self.send_json(200, {"questions": questions})
            return
        match = re.fullmatch(r"/api/rooms/([A-Z2-9]{6})", parsed.path)
        if match:
            player_id = parse_qs(parsed.query).get("player_id", [""])[0]
            try:
                self.get_room(match.group(1), player_id)
            except ApiError as error:
                self.send_json(error.status, {"error": str(error)})
            return
        if parsed.path.startswith("/api/"):
            self.send_json(404, {"error": "Unknown API endpoint."})
            return
        super().do_GET()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            payload = self.read_json()
            if parsed.path == "/api/rooms":
                self.create_room(payload)
                return
            if parsed.path == "/api/score":
                self.score_solo(payload)
                return
            match = re.fullmatch(
                r"/api/rooms/([A-Z2-9]{6})/(join|start|answer|next|leave)",
                parsed.path,
            )
            if not match:
                raise ApiError(404, "Unknown API endpoint.")
            code, action = match.groups()
            if action == "join":
                self.join_room(code, payload)
            elif action == "start":
                self.start_room(code, payload)
            elif action == "answer":
                self.submit_answer(code, payload)
            elif action == "next":
                self.next_round(code, payload)
            else:
                self.leave_room(code, payload)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.send_json(400, {"error": "Request must contain valid JSON."})
        except (OSError, ValueError, sqlite3.Error) as error:
            print(f"Local game data error: {error}")
            self.send_json(500, {"error": "The local game database is unavailable."})

    def read_json(self) -> dict:
        raw_length = self.headers.get("Content-Length", "")
        try:
            length = int(raw_length)
        except ValueError as error:
            raise ApiError(400, "Invalid request length.") from error
        if length < 1 or length > self.max_body_size:
            raise ApiError(413, "Request body is empty or too large.")
        value = json.loads(self.rfile.read(length))
        if not isinstance(value, dict):
            raise ApiError(400, "Request body must be a JSON object.")
        return value

    def send_json(self, status: int, value: dict) -> None:
        body = json.dumps(value, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def room_for_action(self, code: str, payload: dict) -> tuple[dict, str]:
        player_id = payload.get("player_id")
        if not isinstance(player_id, str) or len(player_id) > 64:
            raise ApiError(400, "Invalid player session.")
        room = ROOMS.get(code)
        if room is None:
            raise ApiError(404, "Room not found. Check the code and try again.")
        player = room["players"].get(player_id)
        if player is None:
            raise ApiError(403, "This player session is not part of the room.")
        player["last_seen"] = time.time()
        return room, player_id

    def create_room(self, payload: dict) -> None:
        name = clean_name(payload.get("name"))
        questions = prompt_deck_from_database(DATABASE, "unlimited")
        with ROOM_LOCK:
            now = time.time()
            expired_rooms = [
                code
                for code, room in ROOMS.items()
                if now - room["created"] > 7200
            ]
            for expired_code in expired_rooms:
                del ROOMS[expired_code]
            if len(ROOMS) >= 128:
                raise ApiError(503, "The host already has the maximum number of rooms.")
            code = "".join(secrets.choice(ROOM_CODE_ALPHABET) for _ in range(6))
            while code in ROOMS:
                code = "".join(secrets.choice(ROOM_CODE_ALPHABET) for _ in range(6))
            player_id = secrets.token_urlsafe(24)
            room = {
                "code": code,
                "host_id": player_id,
                "players": {
                    player_id: {"name": name, "score": 0, "last_seen": now}
                },
                "questions": questions,
                "round": 0,
                "phase": "lobby",
                "deadline": 0,
                "answers": {},
                "created": now,
            }
            ROOMS[code] = room
            self.send_json(201, {
                "player_id": player_id,
                "room": room_snapshot(room, player_id),
            })

    def score_solo(self, payload: dict) -> None:
        prompt = payload.get("prompt")
        answer = payload.get("answer", "")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ApiError(400, "Choose a prompt from the game catalog.")
        question = prompt_from_database(DATABASE, prompt.strip())
        if question is None:
            raise ApiError(404, "That prompt is no longer in the game catalog.")
        if not isinstance(answer, str) or len(answer) > 70:
            raise ApiError(400, "Answers must be 70 characters or fewer.")
        if answer and (
            len(answer) < 2
            or not re.fullmatch(r"[\w\s&'’.-]+", answer, re.UNICODE)
        ):
            raise ApiError(400, "Use words, numbers, spaces, or simple punctuation.")
        answer = " ".join(answer.split())
        result = score_from_database(
            DATABASE,
            question["prompt"],
            answer,
            question["lists"],
            question["scoring_mode"],
            accept_uncorrected=payload.get("accept_uncorrected") is True,
        )
        self.send_json(200, result)

    def get_room(self, code: str, player_id: str) -> None:
        with ROOM_LOCK:
            room = ROOMS.get(code)
            if room is None:
                raise ApiError(404, "Room not found.")
            snapshot = room_snapshot(room, player_id)
            room["players"][player_id]["last_seen"] = time.time()
            self.send_json(200, snapshot)

    def join_room(self, code: str, payload: dict) -> None:
        name = clean_name(payload.get("name"))
        with ROOM_LOCK:
            room = ROOMS.get(code)
            if room is None:
                raise ApiError(404, "Room not found. Check the code and try again.")
            if room["phase"] != "lobby":
                raise ApiError(409, "This dive has already started.")
            if len(room["players"]) >= 8:
                raise ApiError(409, "This room is full (maximum 8 divers).")
            player_id = secrets.token_urlsafe(24)
            room["players"][player_id] = {
                "name": name,
                "score": 0,
                "last_seen": time.time(),
            }
            self.send_json(201, {
                "player_id": player_id,
                "room": room_snapshot(room, player_id),
            })

    def start_room(self, code: str, payload: dict) -> None:
        with ROOM_LOCK:
            room, player_id = self.room_for_action(code, payload)
            if room["host_id"] != player_id:
                raise ApiError(403, "Only the host can start the dive.")
            if room["phase"] != "lobby":
                raise ApiError(409, "This room has already started.")
            if len(room["players"]) < 2:
                raise ApiError(409, "A second player must join before starting.")
            room["phase"] = "question"
            room["deadline"] = time.time() + 25
            self.send_json(200, {"room": room_snapshot(room, player_id)})

    def submit_answer(self, code: str, payload: dict) -> None:
        answer = payload.get("answer", "")
        if not isinstance(answer, str) or len(answer) > 70:
            raise ApiError(400, "Answers must be 70 characters or fewer.")
        answer = " ".join(answer.split())
        if answer and (len(answer) < 2 or not re.fullmatch(r"[\w\s&'’.-]+", answer, re.UNICODE)):
            raise ApiError(400, "Use words, numbers, spaces, or simple punctuation.")
        with ROOM_LOCK:
            room, player_id = self.room_for_action(code, payload)
            if room["phase"] != "question":
                raise ApiError(409, "The room is not accepting answers right now.")
            if player_id in room["answers"]:
                raise ApiError(409, "Your answer for this round is already locked.")
            if time.time() >= room["deadline"]:
                room_snapshot(room, player_id)
                raise ApiError(409, "Time is up for this round.")
            question = room["questions"][room["round"] % len(room["questions"])]
            score = score_from_database(
                DATABASE,
                question["prompt"],
                answer,
                question["lists"],
                question.get("scoring_mode", "frequency"),
                accept_uncorrected=payload.get("accept_uncorrected") is True,
            )
            if "suggestion" in score or score.get("invalid_answer"):
                self.send_json(200, score)
                return
            tier, points = score["tier"], score["points"]
            player = room["players"][player_id]
            player["score"] += points
            room["answers"][player_id] = {
                "answer": answer,
                "tier": tier,
                "points": points,
                "score": player["score"],
                "review_required": score["review_required"],
                "scoring_source": score["source"],
            }
            if len(room["answers"]) == len(room["players"]):
                room["phase"] = "reveal"
            self.send_json(200, {"room": room_snapshot(room, player_id)})

    def next_round(self, code: str, payload: dict) -> None:
        with ROOM_LOCK:
            room, player_id = self.room_for_action(code, payload)
            if room["host_id"] != player_id:
                raise ApiError(403, "Only the host can advance the dive.")
            if room["phase"] != "reveal":
                raise ApiError(409, "Wait until every diver has answered.")
            room["round"] += 1
            room["answers"] = {}
            room["phase"] = "question"
            room["deadline"] = time.time() + 25
            self.send_json(200, {"room": room_snapshot(room, player_id)})

    def leave_room(self, code: str, payload: dict) -> None:
        with ROOM_LOCK:
            room, player_id = self.room_for_action(code, payload)
            del room["players"][player_id]
            room["answers"].pop(player_id, None)
            if not room["players"]:
                del ROOMS[code]
            elif room["host_id"] == player_id:
                room["host_id"] = next(iter(room["players"]))
            self.send_json(200, {"left": True})

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.address_string()} - {format % args}")


class GameServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Krillion LAN game server.")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    handler = partial(GameHandler, directory=str(ROOT))
    with GameServer((args.host, args.port), handler) as server:
        print(f"Krillion LAN server listening on http://{args.host}:{args.port}")
        print("Share this computer's LAN IP and room code with players on the same network.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopping Krillion LAN server.")


if __name__ == "__main__":
    main()
