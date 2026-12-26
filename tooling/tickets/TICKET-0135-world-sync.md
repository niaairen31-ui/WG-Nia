---
id: TICKET-0135
slug: world-sync
title: Update the world -- in one click, prod takes a world as the sandbox holds it
type: feature
status: live-gate
created: 2026-12-25
model_lane: { intake: opus, recon: opus, exec: sonnet, verify: sonnet }
danger_class: [db_write, destructive_data]
blast_radius: medium
lot_id: LOT-0135-world-sync.md
brief_ids: [A, B, C]
current_brief: C
schema_version_touched: none
retry_count: 0
---

## Request (verbatim, as Nia stated it)

> The ticket 0134 is merged. Here is the handover to open the ticket 0135.

> A moi je veux juste la facons la plus propre possible de reporté de la
> sandbox à la prod. Concrètement ce que je vais faire c'est me commencé un
> monde avec quelques éléments. Ensuite, je vais jouer un personnage de mon
> choiz dans la sandbox et faire des commentaires sur les jours pour le
> contenu du monde se remplisse. le but c'est que plus j'en fais dans le même
> monde, moins j'ai besoin d'en faire parce que plus ils correspondent a ce
> qu'elles devraient correspondre. Je ne vais pas regarder tous les données
> transféré de la sanbox a la prod, c'est impossible. Je veux clické sur ''
> Mettre a jour le monde'' et c'est fait.

> 1

## Clarifications resolved (intake)

- Measured on `main` at `315f8b8` (TICKET-0134 and TICKET-0136 merged; schema
  v2.34). LOT R-01 to R-11.
- The series had reserved this ticket for replaying the accepted corrections
  in prod. That plan is dropped: some corrections would have failed and asked
  to be read, which Nia rules out.
- « 1 » answers: do the character she plays in the sandbox and his days come
  to prod with the world? Yes, everything comes.
- No migration: neither the world's schema nor the desk's journal moves.
- Every brief was built and run in the chat before delivery, on a throwaway
  clone; each carries its patch (LOT, « How this lot is built »).

## Decisions locked (do not re-litigate without Nia)

- One click, « Mettre à jour le monde », and it is done: no list, no review.
- Prod takes the whole world, the played character and his days included.
  Rejected: the world's content without them (his traces are in events,
  knowledge and relations).
- Rejected: carrying the corrections one by one (codes A to G of 2026-12-24,
  never answered).
- Kept from TICKET-0132 and TICKET-0133: the sandbox never writes prod. Prod
  pulls, so the button is in prod's header.

Told to Nia with the question she answered « 1 » to: prod is copied before;
an update stops on a day not « Satisfaite »; it warns when the world was
changed in prod; a world with its own entity types or prompts is refused;
shared prompts do not follow.

Drafting decisions, flagged to Nia (reversible):

1. « Recopier » now names the worlds not yet taken to prod before it asks for
   « OUI »: it would erase them.
2. `scripts/world_sync_undo.py` puts prod back as before the last update. It
   is a script, and every world of prod goes back.
3. The last five copies of prod are kept, apart from those of `backup.py`.
4. The header's grey subtitle hides under 1800 px to leave room.

## Carried forward / open

- A world created in the sandbox cannot be taken to prod: create it in prod,
  then « Recopier » (reactivation: Nia creates one there and wants it).
- A world with runtime entity types (reactivation: the ticket that lets such
  a world be deleted, E2 of TICKET-0096).
- A setting made to a shared prompt in the sandbox is made again in prod.

## Acceptance criteria

### Machine-checkable  ->  G1 deterministic gate
- [ ] Prod takes the sandbox's whole world or nothing, after a copy of
      itself, and can go back (INV-76)  -> verify/checks/world_sync.py
- [ ] One click in prod's header, one dialog  -> verify/checks/world_sync_ui.py
- [ ] Every table of a world is carried  -> verify/checks/world_cascade.py
- [ ] The write has one sanctioned site  -> verify/checks/single_canon_write.py
- [ ] Every other check stays green  -> verify/checks/corpus_gate.py

### Live  ->  human gate (Nia)
Once, before the first try: stop the sandbox's cockpit and run
`python scripts/sandbox_copy.py`. It erases what the sandbox holds now. Then
start both cockpits.
- [ ] 1. In the sandbox: play a day, comment it, accept a correction,
      « Satisfaite ».
- [ ] 2. In prod: « Mettre à jour le monde » says « est à jour ». The
      corrected fiche, the character and his day are there.
- [ ] 3. Play another day in the sandbox without copying again, then update:
      prod has both days.
- [ ] 4. With a day not yet « Satisfaite », the click says which one and
      changes nothing.
- [ ] 5. After a change made by hand in prod, the click asks first;
      « Annuler » keeps the change.
- [ ] 6. Another world of prod is as it was.

## Amendment log

| id | brief in flight | what deviated | downstream briefs regenerated |
|----|-----------------|---------------|-------------------------------|
|    |                 |               |                               |
