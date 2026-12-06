# Krillion.2

An independent browser trivia-game demo inspired by the ocean-dive description
and reference screenshots for [krillion.io](https://krillion.io). It is not
affiliated with or endorsed by Krillion, and does not reproduce the site's
source code, artwork, or legal policies.

## Run it

Run the **Krillion LAN preview (port 8001)** or **Krillion scoring server
(port 8000)** task in VS Code, then open or forward that port. Use `server.py`,
not `python3 -m http.server`: the static Python server does not provide the
answer-scoring API. The application uses Python's standard library; no
packages need installing. Python 3.9 or newer is required.

To run it manually:

```sh
python3 server.py --host 0.0.0.0 --port 8001
```

The server creates `krillion.sqlite3` on the first scored answer. It stores
curated answer references, imported frequency counts, and answers awaiting
manual review. Keep this database private to the host machine; it is not
committed to the repository.

For LAN multiplayer, keep the host computer and players on the same local
network. The host opens the game, chooses **LAN Multiplayer → Host a Dive**,
and shares the host computer's LAN address and the displayed room code. Other
players open that address and choose **Join Room**. The host can start after a
second player joins. Up to eight players can join a room.

The Codespaces port is for previewing. For true same-Wi-Fi play, run the server
command on a computer connected to that Wi-Fi and share that computer's LAN IP.

## Modes and scoring

- **Unlimited Dive** keeps cycling through the archive.
- **NBA** and **World Cup** are seven-prompt solo challenges.
- **LAN Multiplayer** synchronizes prompts, answers, and scores through the
  Python server. The server checks answer format and calculates points; clients
  cannot submit their own point totals.
- The six local rarity tiers score 10, 20, 30, 50, 70, or 100 points. Each point
  adds 10 metres to the diver's depth.

## Answer scoring and review

The SQLite database is prompt-specific. For mechanical prompts, the server can
rank answers using corpus occurrence counts imported from a TSV file with these
columns: `prompt`, `answer`, `occurrences`, and `source`. Counts are ranked
within each prompt and source into the six rarity tiers; multiple sources are
ranked separately and their tiers are averaged. The project does not bundle a
licensed, measured language corpus, so until counts are imported the game uses
its small curated tier reference instead. It does not claim that those fallback
tiers are real-world word frequencies.

Import counts with:

```sh
python3 scoring.py import-frequency frequency.tsv
```

Spelling suggestions are drawn from that prompt's known answers and must be
accepted by the player; the game does not silently rewrite an answer. Unknown
answers receive a provisional Schooler score and enter the local manual-review
queue. Prompts marked for hybrid review also enter that queue. Review and
resolve entries on the host machine:

```sh
python3 scoring.py review
python3 scoring.py resolve REVIEW_ID "Abyssal"
```

No LLM provider is configured, and no player answers are sent to an AI service.
LLM assistance needs an explicitly selected provider and data-sharing policy;
until configured, uncertain answers use the manual queue. This demo has no
global answer database or live crowd rankings and is not the original game's
scoring system. LAN rooms and scores exist only in the running host process and
are cleared when the server stops; the local SQLite review database remains on
the host machine.

## Project files

- `index.html` — pixel-art interface and browser game
- `server.py` — standard-library web and LAN room server
- `scoring.py` — SQLite answer/frequency database and manual-review commands
- `tests/test_server.py` — multiplayer room and scoring tests
- `tests/test_scoring.py` — database scoring, import, and review tests
- `TERMS.md` — original terms draft
- `CODE_OF_CONDUCT.md` — community guidelines
- `LICENSE` — MIT License

Project: [rlchisholm-lab/Krillion.2](https://github.com/rlchisholm-lab/Krillion.2)
