---
id: TICKET-0133
slug: atelier-desk
title: The Atelier's desk -- comment a day, an agent proposes the corrections from a closed list, and the rest becomes cards in « Suivi »
type: feature
status: live-gate
created: 2026-12-18
model_lane: { intake: opus, recon: opus, exec: sonnet, verify: sonnet }
danger_class: [db_write]
blast_radius: large
lot_id: LOT-0133-atelier-desk.md
brief_ids: [A, B, C, D, E, F, G]
current_brief: G
schema_version_touched: none
retry_count: 0
---

## Request (verbatim, as Nia stated it)

> Ce que je veux c'est lire le résultat, écrire des commentaires a un agent
> sur ce que je veux changer et il le fait ( couleur des vêtements, action
> qui aurait du être impossible, demande de modification d'un morceau de la
> journée, demande d'ajouter des detail, changer un personnage, generer un
> personnage et n'importe quel autre demande que je pourrais penser…
> l'agent me propose la modification au lore et/ou la jiurnée corriger.

> Je veux que la partie suivi si on fait une liste fermer soit mis en valeur
> dans mes suivi et que chaque "demande d'ajout a la liste soit documenté de
> façon a ce que je comprenne la demande et que si je coche accepté, on
> m'écrive ou me fournisse un texte que je peux copier dans claude ( ici)
> pour ouvrir un ticket.

> Pour le modele, est-ce que l'on pourrait bâtir avec un modele comme je t'ai
> parler tout à l'heure ? ( quite a faire beaucoup de petits appels,
> maintenant j'ai accès a une carte graphique beaucoup plus performante) Vue
> qu'on a une liste fermer . Un modele 14B servira a faire le text lorsque
> tous les decisions sont prises.

> B On le met 0135 comme partie de la série. Le fais aussi ce ticket avant de
> tester si cela fonctionne pour vrai. Si c'est facile a mettre maintenant,
> fais le maintenant.
>
> I1, N1 est-ce que je peux avoir une petite note dans l'interface avec la
> liste? Et pourquoi le reste va dans suivi au lieu de les faire au passage ?
> Ils sont identifiés. O1,R2, S1

## Clarifications resolved (intake)

- Measured on `main` at `994b3b9` (PR #161, TICKET-0132 merged; schema
  v2.34). LOT R-01 to R-20.
- « Pourquoi le reste va dans suivi »: renaming, changing a relation and
  removing a fact already had a creator path (R-08), so they join the list:
  eight kinds instead of five. What stays out has none yet: a missing rule
  and an undone effect (0134), money, items, quests, skills, ranks, new
  places and factions.
- The note with the list is in the Atelier, under the comment box, served
  from the same registry the agent reads.
- Carrying corrections to prod is not small: a correction may name a fiche
  that exists only in the sandbox, and the fact may have moved in prod
  meanwhile. It reuses 0134's replay of accepted corrections. It stays
  0135; this ticket's journal keeps all it needs.
- Every brief was built and run in the chat session before delivery, on a
  throwaway clone; each carries its patch (LOT, « How this lot is built »).

## Decisions locked (do not re-litigate without Nia)

Series (locked with TICKET-0132): A1, C1, D1, E1, F1, G1, H1, J1, K1, L1, M1,
P1 -- see TICKET-0132.

This ticket (2026-12-18):

- B1 -- the journal keeps each accepted correction whole and readable;
  carrying them to prod is TICKET-0135. Rejected: B2, a button in the
  sandbox that writes prod (the sandbox never writes prod, 0132); B3, none.
- I1 -- the day's narrator is told the outfit and the looks of the player
  character and of the people it may name, as the character knows them, in
  prod as in the sandbox. Rejected: I2, later.
- N1, widened -- eight kinds: rewrite a passage, change, add, remove a fact,
  rename, change a relation, create a character, tie an unnamed person to a
  fiche; and the list shown on the page. Rejected: N2, three kinds.
- O1 -- on a doubt, the desk asks Nia among the likeliest answers. Rejected:
  O2, the 14B settling it silently (reactivation: the bench shows the 14B
  right where the small model doubts).
- R2 -- the cards show in « Suivi » in the sandbox and in prod. Rejected:
  R1, the sandbox only.
- S1 -- one ticket, seven briefs, the bench first; the rest does not wait
  for its results. Rejected: S2, the bench alone first.

Drafting decisions, flagged to Nia (reversible):

1. A desk change to a fact is always a `correction`, never a `changement`:
   the old text was wrong, so nobody keeps it.
2. Whether the passage must be rewritten too is never asked: on a doubt the
   rewrite is proposed, one click refuses it.
3. « Satisfaite » does not wait for unanswered corrections; it says how many
   will not be applied. It still waits for the day's people without a fiche.
4. A comment is read while the page waits (a few seconds per comment); one
   at a time.
5. A character made from a comment gets his fiche, goals, knowledge, states
   and links; the other fiches the generator suggests are left out.
6. `CONFIDENCE_FLOOR` starts at 0.6, to be set from the bench.
7. The journal file is `journal.db` with its own version (`j1`) and its own
   document, `desk-journal-schema.md`; the main schema stays v2.34.

## Carried forward / open

- TICKET-0134 -- « Rejouer la journée » (H1), undoing a day's effects, the
  `regle_manquante` cards (D1; the column already takes the value).
- TICKET-0135 (reserved by Nia, 2026-12-18) -- carrying the accepted
  corrections to prod, before Nia tests the series.
- The confidence floor and the decision model: after the bench.

## Acceptance criteria

### Machine-checkable  ->  G1 deterministic gate
- [ ] The closed list, its questions, both decision engines and the bench
      hold together  -> verify/checks/desk_decisions.py
- [ ] The journal is a file of its own that survives « Recopier » (INV-73)
      -> verify/checks/desk_journal.py
- [ ] A comment is read as closed choices, a doubt is asked, the rest becomes
      a card, and nothing in the world changes (INV-74)
      -> verify/checks/desk_agent.py
- [ ] A correction reaches the world only by the creator's click, in the
      sandbox only (INV-74)  -> verify/checks/desk_apply.py
- [ ] The narrator reads the looks the character knows, no more
      -> verify/checks/day_appearance.py
- [ ] The Atelier shows the desk  -> verify/checks/desk_ui.py
- [ ] The cards are read and answered from prod too
      -> verify/checks/desk_cards.py
- [ ] Every other check stays green  -> verify/checks/corpus_gate.py

### Live  ->  human gate (Nia)
Once, with both cockpits stopped: `python
scripts/apply_ticket_0133_desk_prompts.py` with
`$env:WORLD_ENGINE_ENV = "prod"`, then `python scripts/sandbox_copy.py`. In
the sandbox's Création, Prompts: a 14B on the four « Guichet » prompts that
write, the bench's winner (or the same 14B) on « Guichet — une décision ».
- [ ] 1. `python scripts/bench_desk.py` prints one table per installed
      model; the comments in `tooling/bench/desk_comments_fr.json` read like
      Nia's.
- [ ] 2. In the Atelier, a click on a passage aims the comment at it; « Sa
      cape est rouge » gives two proposals, the fact and the passage; ✓ on
      both: the fiche and the narrative are corrected, the original readable.
- [ ] 3. The next day's narrative keeps the corrected outfit.
- [ ] 4. An unclear comment gets a question with its likeliest answers; the
      click carries on.
- [ ] 5. A person without a fiche is created, tied or dropped from the
      Atelier, and « Satisfaite » opens.
- [ ] 6. « Ce que l'agent sait corriger » lists the eight corrections.
- [ ] 7. A request outside the list leaves « Envoyé dans Suivi »; the card
      is in « Suivi » of the sandbox and of prod; « Accepté », then « Copier
      pour Claude », gives a text that opens a ticket here.
- [ ] 8. After `sandbox_copy.py` again, the cards are still there.

## Amendment log

| id | brief in flight | what deviated | downstream briefs regenerated |
|----|-----------------|---------------|-------------------------------|
|    |                 |               |                               |
