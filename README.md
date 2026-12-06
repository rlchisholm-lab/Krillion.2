# Krillion.2

An independent browser trivia-game demo inspired by the ocean-dive description
and reference screenshots for [krillion.io](https://krillion.io). It is not
affiliated with or endorsed by Krillion, and does not reproduce the site's
source code, artwork, or legal policies.

## Run it

Run the **Krillion LAN preview (port 8001)** task in VS Code, then open or
forward port **8001**. The server uses Python's standard library; no packages
need installing. Python 3.9 or newer is required.

To run it manually:

```sh
python3 server.py --host 0.0.0.0 --port 8001
```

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

This demo has no global answer database or live crowd rankings. It estimates
rarity from a small local answer reference; unknown answers receive Schooler.
That estimate cannot fact-check answers and is not the original game's scoring
system. LAN rooms and scores exist only in the running host process and are
cleared when the server stops.

## Project files

- `index.html` — pixel-art interface and browser game
- `server.py` — standard-library web and LAN room server
- `tests/test_server.py` — multiplayer room and scoring tests
- `TERMS.md` — original terms draft
- `CODE_OF_CONDUCT.md` — community guidelines
- `LICENSE` — MIT License

Project: [rlchisholm-lab/Krillion.2](https://github.com/rlchisholm-lab/Krillion.2)
