# Terms of Use

**Draft for this independent project — last updated December 6, 2026**

These terms apply to the Krillion.2 browser-game files and any project-hosted
version of them ("the Project"). This is an independent fan-made work, not an
official Krillion service, and is not affiliated with or endorsed by Krillion,
krillion.io, or krillion.com.

## Using the Project

You may play the Project and use, modify, and redistribute its code under the
MIT License in `LICENSE`. Do not misrepresent this independent project as an
official service or imply endorsement by another person or organization.

## Availability and changes

The Project is provided as-is. It may change, be unavailable, or be removed
without notice. It does not provide accounts, shared leaderboards, or live
community answer rankings. LAN rooms and scores are held in memory by the
person hosting the Python server and are lost when that server stops. The
Project does not need an account.

The independent demo uses a small local answer reference to estimate rarity
unless the host imports corpus frequency counts. Such counts are ranked within
each prompt and source; they are not live crowd rankings. Answers are not
fact-checked, and scores are not based on other players' submissions. Unlimited
Dive and the optional NBA and World Cup modes are available without accounts.
In LAN rooms, the host's server checks answer format and calculates scores,
but participants should only join rooms hosted by someone they trust on their
local network.

The host's SQLite database, or the configured PostgreSQL database for a Vercel
deployment, may retain answers awaiting manual review and imported frequency
reference data. The operator is responsible for protecting that database and
deciding how long to keep it. No answers are sent to an LLM by default. An
answer must match a known answer for its prompt to receive points; unmatched
answers receive zero points and are not added to the review queue. This is not a
live rarity calculation.

## Disclaimers and liability

To the extent permitted by applicable law, the Project is provided without
warranties, and its contributors are not liable for indirect or consequential
losses arising from its use. Nothing in these terms limits rights or remedies
that cannot lawfully be limited.

## Changes and contact

These terms may be updated alongside the Project. Continued use after an
updated version is published means the updated terms apply to future use.
For project questions, open an issue in the repository where you obtained it.

This draft is not legal advice and has not been reviewed for any particular
jurisdiction. It is not Krillion's Terms of Service.
