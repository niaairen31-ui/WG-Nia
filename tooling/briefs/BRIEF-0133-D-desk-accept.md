<!-- slug: desk-accept -->
# BRIEF 0133-D — "« Accepter » and the desk's routes"

Lot: LOT-0133-atelier-desk.md (authoritative on conflict)
Depends on: BRIEF-0133-C
Patch: tooling/briefs/BRIEF-0133-D-desk-accept.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/cockpit/crud/entities.py` -> `update_entity` calls `_apply_base_fields(db, entity, data)`; `_link_entity_creation` refuses a germ not `approved`.
- `src/world_engine/cockpit/npc_group_commit.py` -> `_commit_npc_row(row, batch, db)` reads `row.payload`, `row.id`, `batch.world_id`.
- `src/world_engine/cockpit/routes/creator.py` -> `attach_germ`, `GermAttachBody`, `germ_candidates`, `_generate_draft_with_l1`, `_compose_entity_creation_brief`.
- `src/world_engine/cockpit/routes/day_runs.py` -> `_active_world_day(batch_id, db)`.

## Facts carried

### R-08 — the creator's write paths
Opened: `cockpit/crud/facets.py`, `crud/relations.py:120-235`, `crud/entities.py:322, 551-660, 701-735, 781-860`, `npc_group_commit.py`, `crud/entity_extras.py`, `lore_write_apply.py`.
Finding: `update_entity_fact_content`, `create_entity_fact` (facet preset scope), `delete_entity_fact`, `create_relation`, `update_relation`, `update_entity` commit themselves. `update_entity`'s `body.entity` is whole-replace: an absent base field is reset. `update_relation` writes `body.notes` as sent, None included. `_commit_npc_row(row, batch, db)` reads `row.id`, `row.payload`, `batch.world_id` only and does not commit. A fact known to all goes through `apply_proposal` (a `world` default).
Consequence: Each kind has one path; a rename sends every base field back, a relation its notes.

### R-09 — the day's germs
Opened: `cockpit/routes/creator.py:61-96, 132-360`; `routes/mutations.py:511-537, 559-604, 646-684`.
Finding: `attach_germ` and `_link_entity_creation` need an `approved` germ; the sandbox leaves it `proposed` (INV-72). `approve_mutation` parks it `approved` and records a review; `reject_mutation` takes a `proposed` or `approved` one. `germ_candidates` reads either.
Consequence: Accepting approves the germ first, by the creator's click.

### R-10 — `proposal_producers.py` PP3
Opened: its implementation.
Finding: Only `_approve_apply_and_commit` and `_apply_mutation` are guarded calls.
Consequence: The desk calls neither; PP3 is unchanged.

### R-11 — publication
Opened: `writes/day_runs.py:59-74`; `cockpit/routes/day_runs.py:89-111`.
Finding: `publier` takes a `text`; `batch.final_result` is never touched; refused while a proposal of the day is `proposed` or `approved`.
Consequence: The corrected text is posted there; nothing new writes `pass_play`.

## Contracts

### C-05 — the agent, `desk_agent.py`
Produced by: C   Consumed by: D
`run_comment(db, jdb, comment, day, draft_character) -> None`: sets the comment's status (`question`, `ready`, `failed` with a reason), commits the journal, never writes `db`. `propose_character(jdb, day, answer, *, comment_id, mutation_id, location_id)`; `name_taken(db, world_id, name, entity_id)`. `desk_day(db, jdb, pass_play) -> DeskDay`.

### C-06 — a proposal's payload, by kind
Produced by: C   Consumed by: D
`passage {number, text}`; `fait_modifier {fact_id, content}`; `fait_ajouter {entity_id or None, facet, content}`; `fait_retirer {fact_id}`; `renommer {entity_id, name}`; `relation {entity_a_id, entity_b_id, type, intensity}`; `personnage_creer {draft, mutation_id or None, location_id or None}`; `personnage_rattacher {mutation_id, entity_id}`. `before_text` of a fact is its text when proposed: « Accepter » compares it.

### C-07 — « Accepter », `cockpit/desk_apply.py`
Produced by: D   Consumed by: D, 0134, 0135
`accept(db, jdb, proposal, world_id)`, `refuse(jdb, proposal)`; `DeskRefused` leaves the proposal `proposed` with its reason.

### C-08 — the desk's routes, `/api/desk/...`
Produced by: D   Consumed by: F
`GET sortes` -> `{kinds: [{key, label, example}]}`; `GET jour/{batch_id}` -> `{batch_id, editable, passages: [{number, text, original}], corrected_text, comments, undecided, germs}`; `POST commentaires`, `commentaires/{id}/repondre|relancer|tout-accepter`, `propositions/{id}/accepter|refuser`, `jour/{batch_id}/personnes/{mutation_id}/creer|rattacher|ecarter`. 403 outside the sandbox, 409 on a day not `a_lire`.

## Context

The only step of the ticket that lets the desk change a world. It goes through what the creator's sheets already call, on her click, in the sandbox.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0133-D-desk-accept.patch`.
   It holds:
   - `.claude/rules/desk.md` (edited)
   - `src/world_engine/cockpit/app.py` (edited)
   - `src/world_engine/cockpit/desk_apply.py` (new)
   - `src/world_engine/cockpit/routes/desk.py` (new)
   - `tooling/verify/checks/desk_apply.py` (new)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - `cockpit/desk_apply.py`: C-07, eight appliers. The two files have no common transaction: the proposal is committed `applying` before any write.
   - `cockpit/routes/desk.py`: C-08, 403 outside the sandbox before any read; mounted in `app.py`.
   - INV-74 in `.claude/rules/desk.md`.
   - Check `desk_apply.py`.
4. Prove the check by the mutations of « Done means », each reverted.

## Scope OUT

- Undoing what a day applied (H1): 0134.
- Prod: no route answers there.
- `day_sandbox.py`, `routes/mutations.py`, `proposal_producers.py`: untouched.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-72, INV-74: the sandbox only; `accept` starts with `require_sandbox()`.
- INV-08, INV-12: no new write or delete site; `delete_entity_fact` is the creator's own, on her click.
- INV-10: facts and relations keep their history.

## Decision rights

STOP: an anchor does not hold; the patch does not apply, or applies with a
conflict; a check named below is red after it; the diff does something this
brief does not say.
ADAPT: « corrupt patch » on Windows -> convert the `.patch` file to LF, apply
again, report. A generated file differs from a previous one -> keep the fresh
one.
REPORT-ONLY: wording, style, anything a reader would do otherwise.

> Any finding not listed above that touches neither a CLAUDE.md invariant nor a
> `danger_class` of this ticket: resolve it by the most conservative option
> available, proceed, and report it. Any finding that touches an invariant or a
> `danger_class` is a STOP, whether or not it is listed.

## Done means

- [ ] PASS, under `tooling/verify/checks/`: `desk_apply.py`, `claude_md_contract.py`, `single_canon_write.py`, `atelier.py`, `proposal_producers.py`,
      `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `desk_apply.py`: drop `require_sandbox()` from `accept` -> DP1 red.
      - `desk_apply.py`: drop the `before_text` comparison of `_same_fact` -> DP3 red.
      - `desk_apply.py`: `kind="changement"` -> DP2 red.
      - `desk_apply.py`: drop `"is_public"` from the rename -> DP2 red.
- [ ] `corpus_gate.py` is red only on the ticket's checks a later brief
      creates, if at all.
- [ ] Live: None: the page comes with F.
- [ ] `/review-step` then `/close-step` (no schema change).

## Docs to update

`.claude/rules/desk.md` (in the patch); `FILE_MAP.md` regenerated.
