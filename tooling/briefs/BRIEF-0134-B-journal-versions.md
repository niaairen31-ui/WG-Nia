<!-- slug: journal-versions -->
# BRIEF 0134-B — "The desk journal at j2: a day's versions, withdrawn effects, a ninth kind"

Lot: LOT-0134-replay-day.md (authoritative on conflict)
Depends on: BRIEF-0134-A (order only)
Patch: tooling/briefs/BRIEF-0134-B-journal-versions.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/models/journal.py` -> `JOURNAL_SCHEMA_VERSION = "j1"`; `PROPOSAL_KINDS` ends with `personnage_rattacher`.
- `src/world_engine/journal_db.py` -> `ensure_journal` calls `create_all` before it reads `JournalMeta`.
- `tooling/verify/checks/desk_journal.py` -> rules `rule_dj1` to `rule_dj7`.

## Facts carried

### R-07 — the journal's schema
Opened: `models/journal.py`; `journal_db.py`; `writes/journal.py`; `desk_reads.py`.
Finding: `ck_desk_proposal_kind` lists the eight kinds; `ensure_journal` makes the missing tables before it reads the version; `corrected_passages` takes the last accepted rewrite of each passage number of a `batch_ref`.
Consequence: The ninth kind needs a table rebuild: journal j2. Without a version number, an old rewrite would replace a new passage. The version is read before any table is made.

## Contracts

### C-03 — the versions, `writes/journal.py`
Produced by: B   Consumed by: C, D, E
`current_generation(jdb, batch_ref) -> int`, 1 without a run; `write_run(jdb, *, world_ref, batch_ref, mode, directives, narrative) -> DeskRun`, which closes the replaced version with `narrative`; `write_removal(...)`, `forget_removal(jdb, row)`; `write_proposal(..., replay_of=None)`. Comments, proposals and removals take the current generation themselves. `desk_reads.thread(jdb, batch_ref, generation=None)`. Commit-free.

## Context

The journal must tell a day's versions apart before anything replays one. This is the ticket's migration.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0134-B-journal-versions.patch`.
   It holds:
   - `desk-journal-schema.md` (edited)
   - `scripts/migrate_journal_j2.py` (new)
   - `src/world_engine/desk_reads.py`, `journal_db.py`, `models/journal.py`, `writes/journal.py` (edited)
   - `tooling/verify/checks/desk_journal.py`, `json_ui_boundary.py` (edited)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - `desk_run`, `desk_removal`; `generation` on comments and proposals; `replay_of`; the kind `action_impossible` in the CHECK. A day never replayed has no run and reads as version 1.
   - `migrate_journal_j2.py`: one transaction, a copy kept as `journal.j1.db`, a second run does nothing.
   - `ensure_journal` refuses another version before it makes a table, and names the script.
   - `desk_reads` shows the current version's rows alone.
   - Checks: DJ8 (the migration, on a j1 file), DJ9 (the versions). DJ5 accepts `action_impossible` ahead of the list until brief D; two JSON columns allow-listed.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- Offering the ninth kind: brief D.
- The world's schema: it stays at its version; no `migrate_v2_*`.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-73: the journal stays on its own metadata, written by `writes/journal.py` alone.
- INV-20: `directives` and `payload` reach no page.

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

- [ ] PASS, under `tooling/verify/checks/`: `desk_journal.py`, `json_ui_boundary.py`, `single_canon_write.py`, `desk_agent.py`, `desk_apply.py`, `desk_cards.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `migrate_journal_j2.py`: drop `_create(connection, "desk_removal")` -> DJ8 red.
      - `migrate_journal_j2.py`: `ROLLBACK` -> `COMMIT` -> DJ8 red.
      - `desk_reads.py`: drop the generation from `corrected_passages` -> DJ9 red.
      - `writes/journal.py`: drop `replaced.narrative = narrative` -> DJ9 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      red only on the ticket's checks a later brief creates, if at all.
- [ ] Live: From this brief on, a cockpit refuses the old journal: Nia runs the migration (ticket, Live).
- [ ] `/review-step` then `/close-step`.

## Docs to update

`desk-journal-schema.md` (in the patch); `FILE_MAP.md` regenerated.
