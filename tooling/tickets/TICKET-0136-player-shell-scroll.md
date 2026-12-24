---
id: TICKET-0136
slug: player-shell-scroll
title: The player shell scrolls -- the character creation can be reached and submitted
type: bug
status: live-gate
created: 2026-12-23
model_lane: { intake: opus, recon: opus, exec: sonnet, verify: sonnet }
danger_class: []
blast_radius: small
lot_id: LOT-0136-player-shell-scroll.md
brief_ids: [A]
current_brief: A
schema_version_touched: none
retry_count: 0
---

## Request (verbatim, as Nia stated it)

> En passant, je ne peux pas créer de nouveau personnage dans la vue joueur
> parce que je ne peux pas scroll douwn.

## Clarifications resolved (intake)

- Reproduced on `main` after TICKET-0133 in Chrome, on the committed build:
  with a page longer than the window, the wheel moves nothing and the last
  button stays at 1794 px in a 900 px window. With the fix it is at 884 px
  after scrolling.
- Cause: `frontend/public/shared.css:11` clips `html, body`. The cockpit
  scrolls inside its panels; `/jouer` links the same file and has none.

## Decisions locked (do not re-litigate without Nia)

- None was open. Drafting decisions, flagged to Nia (reversible):
  1. A ticket of its own, numbered 0136 because 0134 and 0135 are taken; it
     runs before them, since it blocks the player shell.
  2. The fix is in the player bundle only. Rejected: relaxing `html, body`
     in `shared.css` (the cockpit's panels depend on it).

## Carried forward / open

- Seen on the same screen, not fixed here: the base skills read in English
  (`physical`, `agility`) and each law shows its number after a bullet.
  Nia decides whether they become a ticket.

## Acceptance criteria

### Machine-checkable  ->  G1 deterministic gate
- [ ] The player shell's root scrolls, in the source and in the build
      -> verify/checks/player_shell.py
- [ ] The committed build matches the sources
      -> verify/checks/frontend_build_fresh.py
- [ ] Every other check stays green  -> verify/checks/corpus_gate.py

### Live  ->  human gate (Nia)
- [ ] 1. `/jouer`, « Créer mon personnage »: the page scrolls to « Soumettre
      mon personnage ».
- [ ] 2. The cockpit (Création, Journée, Suivi) scrolls as before.

## Amendment log

| id | brief in flight | what deviated | downstream briefs regenerated |
|----|-----------------|---------------|-------------------------------|
|    |                 |               |                               |
