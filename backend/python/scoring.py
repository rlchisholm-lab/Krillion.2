#!/usr/bin/env python3
"""SQLite-backed answer references, corpus frequencies, and review queue."""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import random
import sqlite3
import sys
import time
from pathlib import Path
from typing import Optional

from .wikipedia import PAGEVIEW_SOURCE, fetch_category_pageviews


ROOT = Path(__file__).resolve().parents[2]
DATABASE = ROOT / "krillion.sqlite3"
PROMPT_DATA = Path(__file__).with_name("prompts.json")
PROMPT_CATALOG_VERSION = "1"
TIERS = (
    ("Plankton", 10),
    ("Minnow", 20),
    ("Schooler", 30),
    ("Reef dweller", 50),
    ("Abyssal", 70),
    ("One in a Krillion", 100),
)


def normalize_answer(value: str) -> str:
    return "".join(character for character in value.casefold() if character.isalnum())


def invalid_answer_result() -> dict:
    return {
        "invalid_answer": True,
        "message": "That is not a known answer for this prompt. Try a valid answer.",
        "tier": "No answer",
        "points": 0,
        "source": "Answer not in prompt database",
        "review_required": False,
        "review_saved": False,
    }


def find_spelling_suggestion(
    answer: str, candidates: list[tuple[str, str]]
) -> Optional[str]:
    normalized = normalize_answer(answer)
    if len(normalized) < 4:
        return None

    max_length_difference = 2 if len(normalized) >= 8 else 1
    threshold = 0.72
    unique_candidates = {
        candidate_normalized: candidate
        for candidate, candidate_normalized in candidates
        if candidate_normalized != normalized
        and abs(len(candidate_normalized) - len(normalized)) <= max_length_difference
    }
    matches = sorted(
        [
            (
                difflib.SequenceMatcher(
                    None, normalized, candidate_normalized
                ).ratio(),
                candidate,
            )
            for candidate_normalized, candidate in unique_candidates.items()
        ],
        reverse=True,
    )
    if not matches or matches[0][0] < threshold:
        return None
    if len(matches) > 1 and matches[0][0] - matches[1][0] < 0.04:
        return None
    return matches[0][1]


def _seed_prompt_catalog(connection: sqlite3.Connection) -> None:
    catalog = json.loads(PROMPT_DATA.read_text(encoding="utf-8"))
    if not isinstance(catalog, dict):
        raise ValueError("The prompt catalog must be a JSON object.")

    seeded = 0
    for mode in ("archive", "nba", "worldcup"):
        questions = catalog.get(mode)
        if not isinstance(questions, list):
            raise ValueError(f"The prompt catalog is missing the {mode} deck.")
        for question in questions:
            if not isinstance(question, dict):
                raise ValueError(f"Invalid prompt data in the {mode} deck.")
            prompt = question.get("prompt")
            lists = question.get("lists")
            scoring_mode = question.get("scoring_mode", "frequency")
            if (
                not isinstance(prompt, str)
                or not prompt.strip()
                or not isinstance(lists, list)
                or len(lists) != len(TIERS)
                or scoring_mode not in ("frequency", "hybrid")
            ):
                raise ValueError(f"Invalid prompt data for {prompt!r}.")
            connection.execute(
                """
                INSERT OR IGNORE INTO game_prompt (prompt, mode, scoring_mode)
                VALUES (?, ?, ?)
                """,
                (prompt, mode, scoring_mode),
            )
            for tier_index, answers in enumerate(lists):
                if not isinstance(answers, list):
                    raise ValueError(f"Invalid answer tiers for {prompt!r}.")
                for answer in answers:
                    if not isinstance(answer, str) or not normalize_answer(answer):
                        raise ValueError(f"Invalid answer in prompt {prompt!r}.")
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO answer_reference
                        (prompt, normalized_answer, answer, tier_index)
                        VALUES (?, ?, ?, ?)
                        """,
                        (prompt, normalize_answer(answer), answer, tier_index),
                    )
            seeded += 1

    if not seeded:
        raise ValueError("The prompt catalog is empty.")
    connection.execute(
        """
        INSERT INTO prompt_catalog_metadata (name, value)
        VALUES ('version', ?)
        ON CONFLICT(name) DO UPDATE SET value = excluded.value
        """,
        (PROMPT_CATALOG_VERSION,),
    )
    connection.commit()


def connect(database: Path = DATABASE) -> sqlite3.Connection:
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS answer_reference (
            prompt TEXT NOT NULL,
            normalized_answer TEXT NOT NULL,
            answer TEXT NOT NULL,
            tier_index INTEGER NOT NULL CHECK (tier_index BETWEEN 0 AND 5),
            PRIMARY KEY (prompt, normalized_answer)
        );
        CREATE TABLE IF NOT EXISTS answer_frequency (
            prompt TEXT NOT NULL,
            normalized_answer TEXT NOT NULL,
            answer TEXT NOT NULL,
            occurrences INTEGER NOT NULL CHECK (occurrences > 0),
            source TEXT NOT NULL,
            PRIMARY KEY (prompt, normalized_answer, source)
        );
        CREATE TABLE IF NOT EXISTS answer_review (
            id INTEGER PRIMARY KEY,
            prompt TEXT NOT NULL,
            normalized_answer TEXT NOT NULL,
            answer TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'resolved')),
            resolved_tier INTEGER CHECK (resolved_tier BETWEEN 0 AND 5),
            created_at REAL NOT NULL,
            UNIQUE (prompt, normalized_answer)
        );
        CREATE TABLE IF NOT EXISTS game_prompt (
            prompt TEXT PRIMARY KEY,
            mode TEXT NOT NULL CHECK (mode IN ('archive', 'nba', 'worldcup')),
            scoring_mode TEXT NOT NULL CHECK (scoring_mode IN ('frequency', 'hybrid'))
        );
        CREATE TABLE IF NOT EXISTS prompt_catalog_metadata (
            name TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )
    version = connection.execute(
        "SELECT value FROM prompt_catalog_metadata WHERE name = 'version'"
    ).fetchone()
    if version is None or version["value"] != PROMPT_CATALOG_VERSION:
        _seed_prompt_catalog(connection)
    return connection


def _prompt_data(
    connection: sqlite3.Connection, prompt: str
) -> Optional[dict]:
    row = connection.execute(
        "SELECT prompt, mode, scoring_mode FROM game_prompt WHERE prompt = ?",
        (prompt,),
    ).fetchone()
    if row is None:
        return None

    lists: list[list[str]] = [[] for _ in TIERS]
    answers = connection.execute(
        """
        SELECT answer, tier_index FROM answer_reference
        WHERE prompt = ? ORDER BY tier_index, normalized_answer
        """,
        (prompt,),
    ).fetchall()
    for answer in answers:
        lists[answer["tier_index"]].append(answer["answer"])
    return {
        "prompt": row["prompt"],
        "lists": lists,
        "scoring_mode": row["scoring_mode"],
        "category": row["mode"],
    }


def prompt_from_database(database: Path, prompt: str) -> Optional[dict]:
    connection = connect(database)
    try:
        return _prompt_data(connection, prompt)
    finally:
        connection.close()


def prompt_deck_from_database(database: Path, mode: str) -> list[dict]:
    deck_mode = {"unlimited": "archive", "nba": "nba", "worldcup": "worldcup"}.get(mode)
    if deck_mode is None:
        raise ValueError("Choose unlimited, nba, or worldcup mode.")

    connection = connect(database)
    try:
        prompts = connection.execute(
            "SELECT prompt FROM game_prompt WHERE mode = ? ORDER BY prompt",
            (deck_mode,),
        ).fetchall()
        deck = []
        for row in prompts:
            question = _prompt_data(connection, row["prompt"])
            if question is not None:
                deck.append(question)
        if not deck:
            raise ValueError(f"The {mode} prompt deck is empty.")
        random.shuffle(deck)
        return deck
    finally:
        connection.close()


def register_question(
    connection: sqlite3.Connection, prompt: str, lists: list[list[str]]
) -> None:
    for tier_index, answers in enumerate(lists):
        for answer in answers:
            normalized = normalize_answer(answer)
            if normalized:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO answer_reference
                    (prompt, normalized_answer, answer, tier_index)
                    VALUES (?, ?, ?, ?)
                    """,
                    (prompt, normalized, answer, tier_index),
                )


def suggest_answer(
    connection: sqlite3.Connection, prompt: str, answer: str
) -> Optional[str]:
    rows = connection.execute(
        """
        SELECT answer, normalized_answer FROM (
            SELECT answer, normalized_answer, 0 AS priority
            FROM answer_reference WHERE prompt = ?
            UNION ALL
            SELECT answer, normalized_answer, 1 AS priority
            FROM answer_frequency WHERE prompt = ?
        )
        ORDER BY normalized_answer, priority, answer COLLATE NOCASE
        """,
        (prompt, prompt),
    ).fetchall()
    return find_spelling_suggestion(
        answer,
        [(row["answer"], row["normalized_answer"]) for row in rows],
    )


def _frequency_tier(
    connection: sqlite3.Connection, prompt: str, normalized: str
) -> Optional[tuple[int, str]]:
    matches = connection.execute(
        """
        SELECT occurrences, source FROM answer_frequency
        WHERE prompt = ? AND normalized_answer = ?
        ORDER BY occurrences DESC
        """,
        (prompt, normalized),
    ).fetchall()
    if not matches:
        return None

    tier_indexes = []
    sources = []
    for match in matches:
        source = match["source"]
        counts = [
            row["occurrences"]
            for row in connection.execute(
                """
                SELECT occurrences FROM answer_frequency
                WHERE prompt = ? AND source = ?
                """,
                (prompt, source),
            )
        ]
        rarer_rank = sum(count > match["occurrences"] for count in counts)
        tier_indexes.append(
            min(5, rarer_rank * 5 // max(1, len(counts) - 1))
        )
        sources.append(source)
    tier_index = round(sum(tier_indexes) / len(tier_indexes))
    return tier_index, f"Frequency database ({', '.join(sorted(sources))})"


def _queue_review(
    connection: sqlite3.Connection, prompt: str, normalized: str, answer: str
) -> None:
    connection.execute(
        """
        INSERT OR IGNORE INTO answer_review
        (prompt, normalized_answer, answer, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (prompt, normalized, answer, time.time()),
    )


def score_answer(
    database: Path,
    prompt: str,
    answer: str,
    lists: list[list[str]],
    scoring_mode: str = "frequency",
    accept_uncorrected: bool = False,
) -> dict:
    connection = connect(database)
    try:
        register_question(connection, prompt, lists)
        normalized = normalize_answer(answer)
        if not normalized:
            connection.commit()
            return {
                "tier": "No answer",
                "points": 0,
                "source": "No answer",
                "review_required": False,
            }

        exact = connection.execute(
            """
            SELECT tier_index FROM answer_reference
            WHERE prompt = ? AND normalized_answer = ?
            """,
            (prompt, normalized),
        ).fetchone()
        reviewed = connection.execute(
            """
            SELECT resolved_tier FROM answer_review
            WHERE prompt = ? AND normalized_answer = ? AND status = 'resolved'
            """,
            (prompt, normalized),
        ).fetchone()
        frequency = _frequency_tier(connection, prompt, normalized)
        if not accept_uncorrected and not (exact or reviewed or frequency):
            suggestion = suggest_answer(connection, prompt, answer)
            if suggestion:
                connection.commit()
                return {"suggestion": suggestion}

        if reviewed:
            tier_index = reviewed["resolved_tier"]
            source = "Manual review"
            needs_review = False
        else:
            if frequency:
                tier_index, source = frequency
                needs_review = scoring_mode == "hybrid"
            elif exact:
                tier_index = exact["tier_index"]
                source = "Curated reference (no corpus frequency imported)"
                needs_review = scoring_mode == "hybrid"
            else:
                connection.commit()
                return invalid_answer_result()

        if needs_review:
            _queue_review(connection, prompt, normalized, answer)

        connection.commit()
        tier, points = TIERS[tier_index]
        return {
            "tier": tier,
            "points": points,
            "source": source,
            "review_required": needs_review,
        }
    finally:
        connection.close()


def import_frequency_file(database: Path, filename: Path) -> int:
    with filename.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        required = {"prompt", "answer", "occurrences", "source"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(
                "TSV must have prompt, answer, occurrences, and source columns."
            )
        entries = []
        for line_number, row in enumerate(reader, start=2):
            prompt = (row["prompt"] or "").strip()
            answer = (row["answer"] or "").strip()
            source = (row["source"] or "").strip()
            try:
                occurrences = int(row["occurrences"])
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Invalid occurrence count on line {line_number}."
                ) from error
            if (
                not prompt
                or not answer
                or not normalize_answer(answer)
                or not source
                or occurrences < 1
            ):
                raise ValueError(f"Invalid frequency entry on line {line_number}.")
            entries.append(
                (prompt, normalize_answer(answer), answer, occurrences, source)
            )
    connection = connect(database)
    try:
        connection.executemany(
            """
            INSERT INTO answer_frequency
            (prompt, normalized_answer, answer, occurrences, source)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(prompt, normalized_answer, source) DO UPDATE SET
                answer = excluded.answer,
                occurrences = excluded.occurrences
            """,
            entries,
        )
        connection.commit()
    finally:
        connection.close()
    return len(entries)


def import_wikipedia_category(
    database: Path, prompt: str, category: str, limit: int = 200
) -> int:
    prompt = prompt.strip()
    if not prompt:
        raise ValueError("Enter the prompt these Wikipedia articles answer.")
    articles = fetch_category_pageviews(category, limit)
    connection = connect(database)
    try:
        connection.executemany(
            """
            INSERT INTO answer_frequency
            (prompt, normalized_answer, answer, occurrences, source)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(prompt, normalized_answer, source) DO UPDATE SET
                answer = excluded.answer,
                occurrences = excluded.occurrences
            """,
            [
                (prompt, normalize_answer(title), title, views, PAGEVIEW_SOURCE)
                for title, views in articles
            ],
        )
        connection.commit()
    finally:
        connection.close()
    return len(articles)


def list_reviews(database: Path) -> list[dict]:
    connection = connect(database)
    try:
        return [
            dict(row)
            for row in connection.execute(
                """
                SELECT id, prompt, answer, status, created_at
                FROM answer_review WHERE status = 'pending'
                ORDER BY id
                """
            )
        ]
    finally:
        connection.close()


def resolve_review(database: Path, review_id: int, tier_name: str) -> None:
    tier_names = [tier[0].casefold() for tier in TIERS]
    try:
        tier_index = tier_names.index(tier_name.casefold())
    except ValueError as error:
        raise ValueError("Choose one of the six displayed rarity tiers.") from error

    connection = connect(database)
    try:
        row = connection.execute(
            """
            SELECT prompt, normalized_answer, answer FROM answer_review
            WHERE id = ? AND status = 'pending'
            """,
            (review_id,),
        ).fetchone()
        if row is None:
            raise ValueError("Pending review not found.")
        connection.execute(
            """
            INSERT INTO answer_reference
            (prompt, normalized_answer, answer, tier_index)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(prompt, normalized_answer) DO UPDATE SET
                answer = excluded.answer, tier_index = excluded.tier_index
            """,
            (row["prompt"], row["normalized_answer"], row["answer"], tier_index),
        )
        connection.execute(
            """
            UPDATE answer_review SET status = 'resolved', resolved_tier = ?
            WHERE id = ?
            """,
            (tier_index, review_id),
        )
        connection.commit()
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    importer = commands.add_parser("import-frequency", help="Import a corpus TSV.")
    importer.add_argument("filename", type=Path)
    wikipedia = commands.add_parser(
        "import-wikipedia", help="Import Wikipedia category article pageviews."
    )
    wikipedia.add_argument("prompt")
    wikipedia.add_argument("category")
    wikipedia.add_argument("--limit", type=int, default=200)
    commands.add_parser("review", help="List answers awaiting manual review.")
    resolver = commands.add_parser("resolve", help="Resolve one review entry.")
    resolver.add_argument("review_id", type=int)
    resolver.add_argument("tier", choices=[tier[0] for tier in TIERS])
    args = parser.parse_args()
    try:
        if args.command == "import-frequency":
            count = import_frequency_file(DATABASE, args.filename)
            print(f"Imported or updated {count} frequency entries.")
        elif args.command == "import-wikipedia":
            count = import_wikipedia_category(
                DATABASE, args.prompt, args.category, args.limit
            )
            print(f"Imported or updated {count} Wikipedia article frequencies.")
        elif args.command == "review":
            print(json.dumps(list_reviews(DATABASE), indent=2))
        else:
            resolve_review(DATABASE, args.review_id, args.tier)
            print(f"Resolved review {args.review_id} as {args.tier}.")
    except (OSError, sqlite3.Error, ValueError) as error:
        print(f"Scoring database error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
