---
id: TICKET-0137
slug: npc-schedule
title: An NPC's schedule, from the desk to the story
type: feature
status: live-gate
created: 2026-12-27
model_lane: { intake: opus, recon: opus, exec: sonnet, verify: sonnet }
danger_class: [db_write, migration]
blast_radius: medium
lot_id: LOT-0137-npc-schedule.md
brief_ids: [A, B, C, D]
current_brief: D
schema_version_touched: v2.35
retry_count: 0
---

## Request (verbatim, as Nia stated it)

> je joue un peu dans le bac a sable et voila quelques commentaires et image de
> mes résultats. Ce que je voulais dans ce cas, c'est que l'on modifie
> l'horaire du Chapin (un NPC).

> A1, B2 on me propose, mais je peux choisir aussi l'option ''sans lieux
> fixe'', ce qui me pemet d'Ajouter plusieurs lieux ou l'on pourrait retrouver
> le NPC pendant ce moment. C1, D1. je ne vais pas remplir a la main, je test
> l'outil. Je fais le ticket 0137 et ensuite je re-essaye.

## Clarifications resolved (intake)

- Measured on `main` at `bfdf568` (schema v2.34, journal j2). LOT R-01 to R-13.
- Her three comments: « C'est le Chapin qui lui apporte ca nourriture [...] »
  gave a rewrite alone; « Le chapin a comme horraire le matin [...] » gave « Le
  chapin devient Le chapin »; « Change l'horaire du Chapin [...] » gave a
  « Histoire » fact.
- A schedule corrected by hand would have changed nothing either: no day reads
  one (R-04, R-05).
- Every brief was built and run in the chat before delivery; each carries its
  patch (LOT, « How this lot is built »).

## Decisions locked (do not re-litigate without Nia)

- A1 -- the correction holds the moment, the place and the occupation, opened
  when it does not exist. Rejected: A2, moment and place only.
- B2, as Nia reworded it -- when the comment does not say where, places are
  proposed; she may also choose « sans lieu fixe » and add several places
  where the NPC may be found. Rejected: B1, one place only.
- C1 -- the narrator is told who is usually where the day happens, when and
  doing what, and the schedule comes before the last known place. Rejected:
  C2, storing it only.
- D1 -- after a rewrite, the desk also proposes what the comment says that
  lasts. Rejected: D2, one correction per comment.

Told to Nia with C1: an NPC a day or an event moved is found again at his
usual place.

Drafting decisions, flagged to Nia (reversible):

1. The model may only take a place the comment names; any other is asked.
2. One moment per comment, or the whole day. « Matin et soir » is two comments.
3. What the comment names replaces that moment's schedule; the others stay.
4. A replaced occupation stays among his goals, attached to no moment.
5. A non-public NPC never appears this way. An occupation is told as written:
   a secret one must not be written as an occupation.
6. At most eight usual people are told to the narrator.
7. In Play, an NPC is told the occupation of the current phase, no longer his
   most recent one.
8. The question no longer starts with « J'hésite »: some are asked because the
   comment does not say, not on a doubt.

## Carried forward / open

- Several moments in one comment (reactivation: Nia writes one and is
  annoyed).
- A secret occupation behind a cover (reactivation: Nia wants one).
- What the character keeps of a usual person met in the story: no encounter is
  recorded (reactivation: Nia corrects a character who does not know someone he
  met that way).

## Acceptance criteria

### Machine-checkable  ->  G1 deterministic gate
- [ ] One fixed place or several, migrated, written, read and shown
      -> verify/checks/schedule_places.py
- [ ] The narrator knows who is usually there, and the schedule comes first
      (INV-77)  -> verify/checks/day_habits.py
- [ ] The desk reads a schedule, and a lasting correction beside a rewrite
      -> verify/checks/desk_agent.py
- [ ] It is applied on her click alone  -> verify/checks/desk_apply.py
- [ ] The journal migrates to j3  -> verify/checks/desk_journal.py
- [ ] A replayed day tells the schedule  -> verify/checks/desk_replay.py
- [ ] The page takes several answers  -> verify/checks/desk_ui.py
- [ ] The prompt texts are delivered, her edits kept
      -> verify/checks/desk_prompt_delivery.py
- [ ] Every other check stays green  -> verify/checks/corpus_gate.py

### Live  ->  human gate (Nia)
Once, with both cockpits stopped, `$env:PYTHONPATH = "src"`:

    $env:WORLD_ENGINE_ENV = "prod"
    python scripts/backup.py
    python scripts/migrate_v2_35_schedule_places.py
    python scripts/apply_ticket_0137_desk_prompts.py
    $env:WORLD_ENGINE_ENV = "sandbox"
    python scripts/migrate_v2_35_schedule_places.py
    python scripts/apply_ticket_0137_desk_prompts.py
    python scripts/migrate_journal_j3.py

Do not run `sandbox_copy.py`: it would erase what the sandbox holds. A day
played before cannot be replayed any more; play a new one. In the sandbox's
Création, Prompts: the 14B on « Guichet — l'occupation d'un horaire ».
- [ ] 1. « Change l'horaire du Chapin. Le matin, il donne de la moulée aux
      animaux de compagnie » asks where.
- [ ] 2. « Sans lieu fixe, ou un autre lieu », several places ticked,
      « Valider »: the proposal reads « Matin : sans lieu fixe (…) — Donne la
      moulée… ». ✓.
- [ ] 3. His fiche, « La journée de… », shows those places and that occupation.
- [ ] 4. « Rejouer, mêmes dés »: the Chapin is in the story when it happens in
      one of those places in the morning.
- [ ] 5. On a passage, « C'est le Chapin qui lui apporte sa nourriture, de la
      moulée » gives the schedule or the fact, and the passage rewritten
      without the old meal.
- [ ] 6. No « Le chapin devient Le chapin », no « Celle-ci » as a new name.

## Amendment log

| id | brief in flight | what deviated | downstream briefs regenerated |
|----|-----------------|---------------|-------------------------------|
|    |                 |               |                               |
