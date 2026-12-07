# Krillion.2

An independent browser trivia-game demo inspired by the ocean-dive description
and reference screenshots for [krillion.io](https://krillion.io). It is not
affiliated with or endorsed by Krillion, and does not reproduce the site's
source code, artwork, or legal policies.

## Run it

Run the **Krillion LAN preview (port 8001)** or **Krillion scoring server
(port 8000)** task in VS Code, then open or forward that port. Use `server.py`,
not `python3 -m http.server`: the static Python server does not provide the
answer-scoring API. The local server uses only Python's standard library;
Python 3.9 or newer is required. Vercel installs its FastAPI/PostgreSQL
dependencies from `requirements.txt`.

To run it manually:

```sh
python3 server.py --host 0.0.0.0 --port 8001
```

The Python backend is grouped in `backend/python/`: `game.py` holds shared
validation and room-state helpers, while `server.py`, `app.py`, and `scoring.py`
provide local HTTP, Vercel HTTP, and scoring/database concerns. Root launchers
preserve the existing commands and Vercel entrypoint.

To run the Vercel entrypoint checks locally:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Then run the **Test Vercel Python entrypoint** task.

## Deploy on Vercel

Vercel detects the FastAPI entrypoint in `app.py` and installs the dependencies
from `requirements.txt`. Add a managed PostgreSQL database to the Vercel
project (for example, a Neon database from the Vercel Marketplace), set its
pooled PostgreSQL connection string as the `DATABASE_URL` environment
variable for the deployment, then redeploy. Confirm the Vercel project root
contains the committed `app.py`, `requirements.txt`, and `backend/python/`
directory; a deployment that only contains `index.html` serves the page but
returns 404 for every API route. After deployment, open `/api/health`: it
returns JSON with `database: "connected"` when the database is reachable, or
`database: "not_configured"` when solo mode is available but multiplayer is
disabled. A 404 there means the Python entrypoint was not included in that
deployment. The app creates its tables on the first database-backed API
request. Keep `DATABASE_URL` secret; do not commit it.

## Deploy the frontend on Netlify

Netlify can host the static game page, but this project's scoring and
multiplayer API is Python and must run on a separate Python service. Netlify's
build uses `netlify.toml` to publish `index.html` and proxy `/api/*` to that
service. In Netlify, set the `KRILLION_API_URL` environment variable to the
backend's origin (for example, `https://your-api.example.com`), then deploy
from the repository root. The URL must not include a path such as `/api`.

Deploy `app.py` as the Python API on a host that supports FastAPI. For example,
on Render use `pip install -r requirements.txt` as the build command and
`uvicorn app:app --host 0.0.0.0 --port $PORT` as the start command. Configure
`DATABASE_URL` on that API service for persistent Wikipedia frequencies,
reviews, and online multiplayer. Netlify itself does not run this Python API.

Solo scoring works without database setup, using each prompt's bundled
reference answers. Answers not in the prompt's reference or imported frequency
data receive zero points and are not submitted for review. Add a managed
PostgreSQL database and set its pooled connection string as `DATABASE_URL` to
enable persistent answer reviews, imported frequency counts, and online
multiplayer across serverless invocations. Without it, the health endpoint
reports that multiplayer is disabled, and room creation returns a clear
configuration error. Multiplayer on Vercel is online over the internet; the
local `server.py` mode remains for players sharing a Wi-Fi network.

The local server creates `krillion.sqlite3` on the first scored answer. It
stores curated answer references, imported frequency counts, and answers
awaiting manual review. Keep this database private to the host machine; it is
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
It updates the local SQLite database; the matching cloud command writes to the
PostgreSQL database used by Vercel:

```sh
python3 cloud_admin.py import-wikipedia "a pasta dish" "Pasta dishes"
```

Use `--limit 100` to restrict the category to 100 articles. Importing refreshes
the current counts; it requires internet access and a `DATABASE_URL` for the
cloud command. Wikipedia data is not bundled or fetched during gameplay.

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

For Vercel's PostgreSQL database, set `DATABASE_URL` in your local shell and
use the cloud review/import utility instead:

```sh
python3 cloud_admin.py import-frequency frequency.tsv
python3 cloud_admin.py review
python3 cloud_admin.py resolve REVIEW_ID "Abyssal"
```

No LLM provider is configured, and no player answers are sent to an AI service.
Uncertain answers use the manual queue. This demo has no global answer
database or live crowd rankings and is not the original game's scoring system.
Local LAN rooms and scores exist only in the running host process and are
cleared when the server stops; its SQLite review database remains on the host
machine.

## Project files

- `index.html` — pixel-art interface and browser game
- `backend/python/` — domain helpers, APIs, SQLite scoring, Wikipedia importer, and cloud admin
- `app.py` — Vercel entrypoint
- `vercel.json` — includes the HTML page in the Vercel Python function bundle
- `netlify.toml` and `netlify/build.mjs` — build the Netlify page and proxy its API calls
- `server.py` — local-server compatibility launcher
- `cloud_admin.py` — PostgreSQL review/import compatibility launcher
- `tests/test_server.py` — multiplayer room and scoring tests
- `tests/test_scoring.py` — database scoring, import, and review tests
- `TERMS.md` — original terms draft
- `CODE_OF_CONDUCT.md` — community guidelines
- `LICENSE` — MIT License

Project: [rlchisholm-lab/Krillion.2](https://github.com/rlchisholm-lab/Krillion.2)
