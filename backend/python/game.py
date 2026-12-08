"""Shared game validation, room state, and snapshot helpers."""

from __future__ import annotations

import threading
import time

from .scoring import DATABASE, score_answer as score_from_database


ROOMS: dict[str, dict] = {}
ROOM_LOCK = threading.RLock()
TIERS = (
    ("Plankton", 10),
    ("Minnow", 20),
    ("Schooler", 30),
    ("Reef dweller", 50),
    ("Abyssal", 70),
    ("One in a Krillion", 100),
)


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def clean_name(value: object) -> str:
    if not isinstance(value, str):
        raise ApiError(400, "Enter a player name.")
    name = " ".join(value.split())
    if not name or len(name) > 20:
        raise ApiError(400, "Player names must be 1–20 characters.")
    return name


def clean_questions(value: object) -> list[dict]:
    if not isinstance(value, list) or not 1 <= len(value) <= 100:
        raise ApiError(400, "A room needs between 1 and 100 prompts.")
    questions = []
    for question in value:
        if not isinstance(question, dict):
            raise ApiError(400, "Invalid prompt data.")
        prompt = question.get("prompt")
        lists = question.get("lists")
        scoring_mode = question.get("scoring_mode", "frequency")
        if (
            not isinstance(prompt, str)
            or not prompt.strip()
            or len(prompt) > 100
            or not isinstance(lists, list)
            or len(lists) != len(TIERS)
            or scoring_mode not in ("frequency", "hybrid")
        ):
            raise ApiError(400, "Invalid prompt data.")
        clean_lists = []
        for entries in lists:
            if not isinstance(entries, list) or len(entries) > 100:
                raise ApiError(400, "Invalid answer reference.")
            if any(not isinstance(item, str) or len(item) > 70 for item in entries):
                raise ApiError(400, "Invalid answer reference.")
            clean_lists.append(entries)
        questions.append({
            "prompt": prompt.strip(),
            "lists": clean_lists,
            "scoring_mode": scoring_mode,
        })
    return questions


def score_answer(answer: str, question: dict) -> tuple[str, int]:
    result = score_from_database(
        DATABASE,
        question["prompt"],
        answer,
        question["lists"],
        question.get("scoring_mode", "frequency"),
        accept_uncorrected=True,
    )
    return result["tier"], result["points"]


def room_snapshot(room: dict, player_id: str) -> dict:
    player = room["players"].get(player_id)
    if player is None:
        raise ApiError(404, "Your player session has expired. Rejoin the room.")

    now = time.time()
    stale_players = [
        participant_id
        for participant_id, participant in room["players"].items()
        if participant_id != player_id and now - participant["last_seen"] > 90
    ]
    for participant_id in stale_players:
        del room["players"][participant_id]
        room["answers"].pop(participant_id, None)
        if room["host_id"] == participant_id and room["players"]:
            room["host_id"] = next(iter(room["players"]))

    if room["phase"] == "question" and now >= room["deadline"]:
        for participant_id, participant in room["players"].items():
            if participant_id not in room["answers"]:
                room["answers"][participant_id] = {
                    "answer": "",
                    "tier": "No answer",
                    "points": 0,
                    "score": participant["score"],
                }
        room["phase"] = "reveal"

    if room["phase"] == "question" and len(room["answers"]) == len(room["players"]):
        room["phase"] = "reveal"

    answers = room["answers"]
    question_data = room["questions"][room["round"] % len(room["questions"])]
    return {
        "code": room["code"],
        "phase": room["phase"],
        "round": room["round"],
        "question_count": len(room["questions"]),
        "question": question_data["prompt"],
        "question_data": question_data,
        "time_remaining": max(0, room["deadline"] - now) if room["phase"] == "question" else 0,
        "is_host": room["host_id"] == player_id,
        "you_answered": player_id in answers,
        "your_result": answers.get(player_id) if room["phase"] == "reveal" else None,
        "players": [
            {
                "name": participant["name"],
                "score": participant["score"],
                "answered": participant_id in answers,
                "is_host": participant_id == room["host_id"],
                "is_you": participant_id == player_id,
            }
            for participant_id, participant in room["players"].items()
        ],
        "answers": [
            {"name": room["players"][participant_id]["name"], **result}
            for participant_id, result in answers.items()
            if participant_id in room["players"]
        ] if room["phase"] == "reveal" else [],
    }
