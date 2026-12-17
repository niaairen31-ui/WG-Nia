---
id: TICKET-0132
slug: sandbox-atelier
title: A sandbox copy of the database where a day's proposals apply themselves, and the Atelier page that reads a day and moves to the next
type: feature
status: live-gate
created: 2026-12-17
model_lane: { intake: opus, recon: opus, exec: sonnet, verify: sonnet }
danger_class: [db_write, destructive_data]
blast_radius: medium
lot_id: LOT-0132-sandbox-atelier.md
brief_ids: [A, B, C, D]
current_brief: D
schema_version_touched: none
retry_count: 0
---

## Request (verbatim, as Nia stated it)

> Ok, je t'explique l'enjeu, je trouve encore que les revues sont lourdes, je
> dois me déplacer a plein de place, je veux que je demande quelque chose a un
> agent, on me propose. Je veux faire un test. des journées en série, sans
> approbation de ma part. Ce que je veux c'est lire le résultat, écrire des
> commentaires a un agent sur ce que je veux changer et il le fait ( couleur
> des vêtements, action qui aurait du être impossible, demande de modification
> d'un morceau de la journée, demande d'ajouter des detail, changer un
> personnage, generer un personnage et n'importe quel autre demande que je
> pourrais penser… l'agent me propose la modification au lore et/ou la
> jiurnée corriger. Est-ce que ce serait possible ?

> Journée 1 — je commente ce qui devrais être arriver. Quand je suis
> satisfaite , journée 2 — je commente, quand je suis satisfaite, journée 3…
>
> Je veux que la partie suivi si on fait une liste fermer soit mis en valeur
> dans mes suivi et que chaque "demande d'ajout a la liste soit documenté de
> façon a ce que je comprenne la demande et que si je coche accepté, on
> m'écrive ou me fournisse un texte que je peux copier dans claude ( ici)
> pour ouvrir un ticket. On fera le design final ensemble par la suite avec
> la connaissance du code.
>
> Pour le modele, est-ce que l'on pourrait bâtir avec un modele comme je t'ai
> parler tout à l'heure ? ( quite a faire beaucoup de petits appels,
> maintenant j'ai accès a une carte graphique beaucoup plus performante) Vue
> qu'on a une liste fermer . Un modele 14B servira a faire le text lorsque
> tous les decisions sont prises.
>
> Je veux un monde test A1

> D, je veux les deux

> E1, F1, G1 pas de suite nommé, H1, J1. Parle moi un peu de comment tu pense
> faire cela du coté interface. Est-ce que j'ouvre toujours mon application
> de la même facons? en ce moment c'est start prod. Je veux voir la
> déclaration de la journée, la résolution en texte et la place pour faire
> mes commentaire dans la même pasge, je veux que cela ne soit pas trop
> lourd.

> K1, L1, M1. No 0132, 0133 et 0134

> Je vais faire les 3 tickets avant de faire mes test et te revenir donc je
> ne pense pas qu'il y a d'enjeux. P1

## Clarifications resolved (intake)

- Measured on `main` at `d3e26af` (PR #160, TICKET-0128 merged; LOT R-01
  to R-27). The series is three tickets: 0132 (this one: the sandbox and
  the day loop), 0133 (the comment desk, its closed list of corrections,
  the « Suivi » cards and the journal), 0134 (« Rejouer la journée », the
  day snapshots and the « règle manquante » report). Nia builds all three
  before testing.
- Copying one world inside the live database would remap the ids of the
  93 tables the world cascade names, JSON payloads included (R-01): the
  sandbox is a copy of the whole database file instead (E1), and the ids
  stay the same.
- A day only proposes; publication waits until none of its proposals
  awaits review (R-08, R-09). In the sandbox the worker approves the
  day's proposals itself, through the path the review buttons use, with no
  review recorded -- the shape `skill_progress` already uses (R-10, R-11).
- `entity_creation` is never applied by `_apply_mutation`: it is realized
  in Création (R-12). `quest_offer_creation` is applied only with the
  creator's confirmation of the secret flags (INV-63). Both stay in the
  sandbox's own review queue (P1) and « Satisfaite » waits for them, as
  C1 of TICKET-0128 already makes publication wait.
- Port 8001 is taken by `.claude/launch.json` (R-05): the sandbox cockpit
  listens on 8002, beside prod on 8000 (K1). The origin guard reads the
  host name only, never the port (R-06).

## Decisions locked (do not re-litigate without Nia)

Series (locked while planning TICKET-0132, 2026-12-17):

- A1 -- the test runs in a test world, never in the real one.
- C1 -- the correction agent chooses from a closed list of kinds of
  correction; a request outside the list becomes a card in « Suivi », and
  « Accepté » gives a text to paste in the chat to open a ticket (0133).
- D1 -- « cette action aurait dû être impossible » gives both the corrected
  day and a « règle manquante » report (0134).
- E1 -- the test world is a copy of the whole database in its own
  environment, `WORLD_ENGINE_ENV=sandbox`, its own file; « Recopier depuis
  la prod » makes a fresh copy. Rejected: E2, copying one world inside the
  prod database (reactivation: Nia wants the test world and the real one
  side by side in one cockpit).
- F1 -- in the sandbox, the worker approves each proposal of the day
  through the same path as the review button; an exception named to
  « Creator control is structural », valid in the sandbox only. Rejected:
  F2, a one-click « Tout approuver » in prod.
- G1 -- Nia writes each day's declaration herself. No named sequel (Nia:
  « pas de suite nommé »).
- H1 -- a snapshot of the sandbox before each day; « Rejouer » restores
  it, applies the accepted corrections and runs the day again (0134).
  Rejected: H2, compensating writes.
- J1 -- the corrections, comments and « Suivi » cards live in a journal
  file beside the sandbox, which survives a copy and a restore (0133).
  Rejected: J2, in the prod database.
- K1 -- prod and the sandbox run side by side, the sandbox marked « BAC À
  SABLE » in the header. Rejected: K2, one at a time on one port.
- L1 -- the loop is one page, « Atelier », a header tab shown only in the
  sandbox. Rejected: L2, a section of Journée.
- M1 -- « Ce qui a changé dans le monde » is folded by default. Rejected:
  M2, always shown.
- P1 -- in 0132 the day's `entity_creation` proposals stay in the
  sandbox's review queue; « Satisfaite » waits for them; the Atelier
  counts them and links to the queue. In 0133 they become desk proposals.
  Rejected: P2, publishing past them.

Drafting decisions of this lot, flagged to Nia (reversible):

1. H1's snapshots land in 0134 and J1's journal in 0133, with their first
   readers (minimal-first): 0132 creates neither.
2. The sandbox port is 8002, not the 8001 named in planning: 8001 is
   `.claude/launch.json`'s test cockpit (R-05).
3. `quest_offer_creation` is left for the creator beside `entity_creation`
   (INV-63 needs her confirmation of the secret flags).
4. The sandbox cockpit refuses to start while the sandbox file does not
   exist, rather than starting on an empty database.
5. « Recopier depuis la prod » is a script (`scripts/sandbox_copy.py`),
   asking « OUI » and refusing while the sandbox cockpit answers on 8002.
6. « Satisfaite » publishes the narrator's text as is; rewriting it stays
   in Journée's « À publier » (0133 brings the rewrite into the Atelier).

## Carried forward / open

- TICKET-0133 -- the comment thread, the desk (a small fast model choosing
  in closed lists, then the 14B writing), the kinds of correction, the
  « Suivi » cards for an addition to the list, the journal (J1), the
  `entity_creation` proposals as desk proposals (P1's second half).
- TICKET-0134 -- the day snapshots (H1), « Rejouer la journée », the
  « règle manquante » report (D1).
- The quest pin at the declaration is not offered in the Atelier (Journée
  keeps it).

## Acceptance criteria

### Machine-checkable  ->  G1 deterministic gate
- [ ] `WORLD_ENGINE_ENV=sandbox` resolves its own file and never combines
      with `WORLD_ENGINE_DATABASE_URL`; `db.IS_SANDBOX` is true only there;
      the copy replaces the sandbox file with prod's and never writes prod;
      the sandbox cockpit listens on 8002 and refuses a missing copy
      -> verify/checks/sandbox_env.py
- [ ] Only the sandbox applies a day's proposals unreviewed: the worker
      applies them after a resolution, through `_approve_apply_and_commit`
      with no review recorded, never an `entity_creation` nor a
      `quest_offer_creation`, and never outside the sandbox (INV-72)
      -> verify/checks/sandbox_apply.py
      -> verify/checks/proposal_producers.py
- [ ] The Atelier reads the active PC's days, the current day's
      declaration, its passages, its effects and what still waits for the
      creator; its routes refuse outside the sandbox; the header shows
      « BAC À SABLE » and the « Atelier » tab only in the sandbox
      -> verify/checks/atelier.py
- [ ] The existing environment, launcher, day, review, shell and corpus
      checks stay green  -> verify/checks/corpus_gate.py

### Live  ->  human gate (Nia)
Before the gate, in a terminal of its own:
`$env:WORLD_ENGINE_ENV = "sandbox"`, `python scripts/sandbox_copy.py`
(answer `OUI`), then `python scripts/cockpit.py --ouvrir`.
- [ ] 1. The sandbox cockpit opens on http://127.0.0.1:8002 with « BAC À
      SABLE » in its header and an « Atelier » tab; prod, started as usual
      in another terminal, runs at the same time on 8000 with neither.
- [ ] 2. In the Atelier, on Aestia (Millys), the declaration is written and
      « Journée en calcul… » shows until the narrative appears in numbered
      passages, the declaration above it.
- [ ] 3. « Ce qui a changé dans le monde » is folded; opened, it lists the
      day's changes as « Appliqué » (and any « À revoir » with its reason);
      the change shows in Création (a knowledge, a relation) without any
      review by Nia.
- [ ] 4. A day that proposed a new person shows « 1 proposition attend ta
      revue — dont 1 création d'entité » and « Satisfaite » is disabled;
      « Ouvrir la file » leads to Création's queue; once handled,
      « Satisfaite » publishes and the declaration box of the next day
      appears.
- [ ] 5. Three days in a row; the day list shows Jour 1 and Jour 2
      « Publiée » and Jour 3 current; clicking Jour 1 shows its text.
- [ ] 6. Prod's Journée and review queue show nothing of these days;
      `python scripts/sandbox_copy.py` again (cockpit stopped) brings the
      sandbox back to prod's state; with the sandbox cockpit running it
      refuses.

## Amendment log

| id | brief in flight | what deviated | downstream briefs regenerated |
|----|-----------------|---------------|-------------------------------|
| AMENDMENT-0132-01 | B | PP3 (INV-14's check) refused day_sandbox.py; RECON missed proposal_producers.py | B (Scope IN 7-8, Done means) |
