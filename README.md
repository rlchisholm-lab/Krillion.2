# Krillion.2

An independent browser trivia-game demo shaped by the ocean-dive description
and reference screenshots provided for [krillion.io](https://krillion.io).
It is not affiliated with or endorsed by Krillion, and does not reproduce the
site's source code, artwork, or legal policies.

## Play

Open `index.html` in a modern browser, or start a local static server:

```sh
python3 -m http.server 8000
```

Then open `http://localhost:8000`. The VS Code task **Krillion preview (port
8000)** also starts the server; use the Ports panel to forward port 8000.

## How it works

- The same seven prompts are selected for everyone by the current UTC date.
- Each prompt has a 25-second timer and takes one open-ended answer.
- Six rarity tiers score 10, 20, 30, 50, 70, or 100 points. A perfect 700-point
  daily dive reaches 7,000 metres.
- The Schooler tier awards 30 points, matching the in-game reference example.
- Unlimited Dive cycles through the prompt archive without a finish line.
- NBA and World Cup modes have their own seven-question prompt sets.
- A completed daily result is saved in this browser for the current UTC day.

This standalone demo has no shared answer database or server. Its small local
reference estimates answer rarity; unknown answers receive the Schooler tier.
It cannot fact-check answers or reproduce live community rankings, so scores
are illustrative rather than crowd-ranked.

## Project files

- `index.html` — responsive game, styles, prompt sets, and local scoring
- `TERMS.md` — original terms draft for this project
- `CODE_OF_CONDUCT.md` — community participation guidelines
- `LICENSE` — MIT License

The terms and conduct documents are original project drafts, not copies or
summaries of Krillion policies, and are not legal advice.
