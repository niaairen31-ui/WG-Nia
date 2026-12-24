---
id: TICKET-0134
slug: replay-day
title: Replay a day -- the sandbox goes back to before it, with Nia's corrections, the actions she declared impossible and the effects she withdrew
type: feature
status: live-gate
created: 2026-12-23
model_lane: { intake: opus, recon: opus, exec: sonnet, verify: sonnet }
danger_class: [db_write, migration, destructive_data]
blast_radius: large
lot_id: LOT-0134-replay-day.md
brief_ids: [A, B, C, D, E, F]
current_brief: F
schema_version_touched: none
retry_count: 0
---

## Request (verbatim, as Nia stated it)

> ticket 0133 est terminer et mergé. Regarde ce qui a été livré, le handover
> et ouvre le ticket 0134.

> A1, B1, C1, D1, E1, F1, G1

## Clarifications resolved (intake)

- Measured on `main` at `98537d4` (TICKET-0133 merged; schema v2.34),
  TICKET-0136 applied. LOT R-01 to R-14.
- The desk journal has a migration, j1 to j2: a new kind changes a CHECK, and
  an old rewrite would show on a new narrative (R-07). The world's schema
  does not move.
- What a day changes today (R-09): its plan's steps, what the character
  knows, events. Not money, not a relation. « Retirer cet effet » covers
  those; a money effect will be covered the day a day has one.
- Every brief was built and run in the chat before delivery, on a throwaway
  clone; each carries its patch (LOT, « How this lot is built »).

## Decisions locked (do not re-litigate without Nia)

Series (locked with TICKET-0132): C1, D1, H1, J1 -- see TICKET-0132.

This ticket (2026-12-23):

- A1 -- « Rejouer » keeps the plan and the dice; only her corrections change
  the day. A second button, « Repartir de la déclaration », does everything
  again. Rejected: A2, always everything; A3, no second button.
- B1 -- an action that should have been impossible: its step is blocked with
  her reason, nothing after it happens, the day is replayed, and the missing
  rule goes to « Suivi ». Rejected: B2, rewriting the passage alone (its
  consequences stay).
- C1 -- the accepted corrections are put back before the day runs; those
  that no longer pass are listed, never forced. Rejected: C2, after.
- D1 -- only a day not yet « Satisfaite » is replayed. Rejected: D2, the
  older ones (it erases the following days; reactivation: a « Suivi » card
  asks for it).
- E1 -- refused when another day moved since; a warning says that what she
  changed by hand is lost. Rejected: E2, the warning alone.
- F1 -- « Retirer cet effet » in « Ce qui a changé », applied by the replay.
  Rejected: F2, a card in « Suivi ».
- G1 -- the replaced version stays readable, folded. Rejected: G2.

Drafting decisions, flagged to Nia (reversible):

1. A rewritten passage is not put back: its narrative is gone. She reads the
   old one in the folded version.
2. « Repartir de la déclaration » forgets the impossible actions and the
   withdrawn effects: they named steps of a plan that no longer exists.
3. The « règle manquante » card is written when the comment is read, not
   when she accepts, like the other cards.
4. A person she answered « Pas de fiche » for stays dropped under « mêmes
   dés »; « Repartir » asks again.
5. « Satisfaite » is not held back by a change that waits for a replay; the
   page says how many wait.
6. A copy that fails (a full disk) never fails the day: the day only cannot
   be replayed.
7. An impossible action is blocked in this day only: the next one could try
   it again until its rule exists.

## Carried forward / open

- TICKET-0135 -- carrying the accepted corrections to prod, before Nia tests
  the series. It can reuse `accepted_corrections` and the ids followed from
  one correction to the next (LOT C-07).
- Editing the declaration before « Repartir » (reactivation: a « Suivi » card
  asks for it).
- The confidence floor and the decision model: after the bench.

## Acceptance criteria

### Machine-checkable  ->  G1 deterministic gate
- [ ] The sandbox is copied before each stage of a day and put back whole
      (INV-75)  -> verify/checks/day_snapshot.py
- [ ] The journal migrates to j2 and keeps a day's versions apart
      -> verify/checks/desk_journal.py
- [ ] A replayed day keeps its dice, blocks the step, rejects the withdrawn
      effects; any other day is untouched  -> verify/checks/day_directives.py
- [ ] An impossible action is read, proposed and carded
      -> verify/checks/desk_agent.py
- [ ] The replay puts each correction back once, opens a version, and a
      refusal changes nothing (INV-75)  -> verify/checks/desk_replay.py
- [ ] The Atelier shows the replay  -> verify/checks/desk_ui.py
- [ ] Every other check stays green  -> verify/checks/corpus_gate.py

### Live  ->  human gate (Nia)
Once, with both cockpits stopped:
`$env:WORLD_ENGINE_ENV = "sandbox"`, `python scripts/migrate_journal_j2.py`;
then `$env:WORLD_ENGINE_ENV = "prod"`,
`python scripts/apply_ticket_0134_desk_rule_prompt.py`; then
`python scripts/sandbox_copy.py`. In the sandbox's Création, Prompts: the
14B on « Guichet — l'action impossible ».
- [ ] 1. On a passage: « Il n'aurait jamais dû pouvoir faire ça » gives
      « Étape N : impossible » with a reason that reads right, and
      « Envoyé dans Suivi : la règle qui manque. »
- [ ] 2. ✓, then « Rejouer la journée… », « Rejouer, mêmes dés »: the
      narrative stops at that action, says why, and what came after is gone
      from « Ce qui a changé ».
- [ ] 3. An outfit corrected before the replay is right in the new narrative,
      and the fiche holds it once.
- [ ] 4. « Retirer cet effet », then a replay: the effect reads « Rejeté —
      Retiré par toi au guichet. »
- [ ] 5. « Repartir de la déclaration » gives another day, the corrected
      fiches kept.
- [ ] 6. « Ancienne version » shows the old narrative and its comments.
- [ ] 7. The « règle manquante » card is in « Suivi », in the sandbox and in
      prod, and its text opens a ticket here.

## Amendment log

| id | brief in flight | what deviated | downstream briefs regenerated |
|----|-----------------|---------------|-------------------------------|
|    |                 |               |                               |
