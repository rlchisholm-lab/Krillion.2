# Krillion.2

An independent browser trivia-game demo inspired by the ocean-dive description
and reference screenshots for [krillion.io](https://krillion.io). It is not
affiliated with or endorsed by Krillion, and does not reproduce the site's
source code, artwork, or legal policies.

## Run it

Run the **Run Krillion (port 8000)** task in VS Code, then open the forwarded
port, or visit <http://localhost:8000>. Use `server.py`, not
`python3 -m http.server`: the game server also provides its scoring and
multiplayer APIs. The server uses Python's standard library; Python 3.12 is
required.

To run it manually:

```sh
python3 server.py --host 0.0.0.0 --port 8000
```

The same local server serves the page and all `/api/*` requests, so the browser
and API always use the same origin. In VS Code/Codespaces, forward port 8000
with HTTP visibility and open that forwarded address; the page's health check
and API calls will use it automatically. The server binds to all interfaces
for port forwarding and LAN play.

The server creates `krillion.sqlite3` when `/api/health` is checked or the
first scored answer is submitted. On first use, it seeds every game prompt and
its curated answer tiers from `backend/python/prompts.json`. The browser loads
shuffled decks from this SQLite catalog, and scoring and typo suggestions use
the same database records. The database also stores imported frequency counts
and answers awaiting manual review. Keep it private to the host machine; it is
not committed to the repository.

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

Wikipedia article titles can also be ranked by their English Wikipedia page
views over the previous 30 complete days. This is a popularity proxy, not a
count of mentions in conversation. Import a category for a matching game prompt:

```sh
python3 -m backend.python.scoring import-wikipedia "a pasta dish" "Pasta dishes"
```

The importer saves only article titles and pageview counts, not article text.
Use `--limit 100` to restrict the category to 100 articles. Importing refreshes
the current counts and requires internet access. Wikipedia data is not bundled
or fetched during gameplay.

For the local SQLite server, import counts with:

```sh
python3 -m backend.python.scoring import-frequency frequency.tsv
```

Close misspellings are automatically corrected only when there is one clear
match among that prompt's known answers. Answers that do not match a known
answer are rejected without points; the player can retry until time expires.
Prompts marked for hybrid review still queue known answers for review. Review
and resolve entries on the host machine:

```sh
python3 -m backend.python.scoring review
python3 -m backend.python.scoring resolve REVIEW_ID "Abyssal"
```

No LLM provider is configured, and no player answers are sent to an AI service.
Uncertain answers use the manual queue. This demo has no global answer
database or live crowd rankings and is not the original game's scoring system.
Local LAN rooms and scores exist only in the running host process and are
cleared when the server stops; its SQLite review database remains on the host
machine.

## Project files

- `index.html` — pixel-art interface and browser game
- `backend/python/` — local HTTP API, SQLite scoring, prompt catalog, and Wikipedia importer
- `server.py` — local-server compatibility launcher
- `tests/test_server.py` — multiplayer room and scoring tests
- `tests/test_scoring.py` — database scoring, import, and review tests
- `TERMS.md` — original terms draft
- `CODE_OF_CONDUCT.md` — community guidelines
- `LICENSE` — MIT License

Project: [rlchisholm-lab/Krillion.2](https://github.com/rlchisholm-lab/Krillion.2)
