#!/usr/bin/env python3
"""Import frequency data and resolve reviews in the Vercel PostgreSQL database."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from .app import ensure_schema
from .scoring import TIERS, normalize_answer
from .wikipedia import PAGEVIEW_SOURCE, fetch_category_pageviews


def connection():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise ValueError("Set DATABASE_URL to the Vercel PostgreSQL connection string.")
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=5)


def import_frequency(filename: Path) -> int:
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
            normalized = normalize_answer(answer)
            if not prompt or not normalized or not source or occurrences < 1:
                raise ValueError(f"Invalid frequency entry on line {line_number}.")
            entries.append((prompt, normalized, answer, occurrences, source))

    with connection() as database:
        ensure_schema(database)
        database.executemany(
            """
            INSERT INTO answer_frequency
            (prompt, normalized_answer, answer, occurrences, source)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (prompt, normalized_answer, source) DO UPDATE SET
                answer = EXCLUDED.answer, occurrences = EXCLUDED.occurrences
            """,
            entries,
        )
    return len(entries)


def import_wikipedia(prompt: str, category: str, limit: int = 200) -> int:
    prompt = prompt.strip()
    if not prompt:
        raise ValueError("Enter the prompt these Wikipedia articles answer.")
    articles = fetch_category_pageviews(category, limit)
    with connection() as database:
        ensure_schema(database)
        database.executemany(
            """
            INSERT INTO answer_frequency
            (prompt, normalized_answer, answer, occurrences, source)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (prompt, normalized_answer, source) DO UPDATE SET
                answer = EXCLUDED.answer, occurrences = EXCLUDED.occurrences
            """,
            [
                (prompt, normalize_answer(title), title, views, PAGEVIEW_SOURCE)
                for title, views in articles
            ],
        )
    return len(articles)


def list_reviews() -> list[dict]:
    with connection() as database:
        ensure_schema(database)
        return database.execute(
            """
            SELECT id, prompt, answer, status, created_at
            FROM answer_review WHERE status = 'pending'
            ORDER BY id
            """
        ).fetchall()


def resolve_review(review_id: int, tier_name: str) -> None:
    try:
        tier_index = next(
            index for index, (name, _points) in enumerate(TIERS)
            if name.casefold() == tier_name.casefold()
        )
    except StopIteration as error:
        raise ValueError("Choose one of the six displayed rarity tiers.") from error

    with connection() as database:
        ensure_schema(database)
        row = database.execute(
            """
            SELECT prompt, normalized_answer, answer FROM answer_review
            WHERE id = %s AND status = 'pending' FOR UPDATE
            """,
            (review_id,),
        ).fetchone()
        if row is None:
            raise ValueError("Pending review not found.")
        database.execute(
            """
            INSERT INTO answer_reference
            (prompt, normalized_answer, answer, tier_index)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (prompt, normalized_answer) DO UPDATE SET
                answer = EXCLUDED.answer, tier_index = EXCLUDED.tier_index
            """,
            (row["prompt"], row["normalized_answer"], row["answer"], tier_index),
        )
        database.execute(
            """
            UPDATE answer_review SET status = 'resolved', resolved_tier = %s
            WHERE id = %s
            """,
            (tier_index, review_id),
        )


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
    resolver = commands.add_parser("resolve", help="Resolve a pending review.")
    resolver.add_argument("review_id", type=int)
    resolver.add_argument("tier", choices=[tier[0] for tier in TIERS])
    args = parser.parse_args()
    try:
        if args.command == "import-frequency":
            count = import_frequency(args.filename)
            print(f"Imported or updated {count} frequency entries.")
        elif args.command == "import-wikipedia":
            count = import_wikipedia(args.prompt, args.category, args.limit)
            print(f"Imported or updated {count} Wikipedia article frequencies.")
        elif args.command == "review":
            print(json.dumps(list_reviews(), indent=2, default=str))
        else:
            resolve_review(args.review_id, args.tier)
            print(f"Resolved review {args.review_id} as {args.tier}.")
    except (OSError, psycopg.Error, ValueError) as error:
        print(f"Cloud scoring database error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
