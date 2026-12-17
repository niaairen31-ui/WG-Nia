<!-- slug: day-auto-apply -->
# BRIEF 0132-B — "In the sandbox, a resolved day's proposals apply themselves"

Lot: LOT-0132-sandbox-atelier.md (authoritative on conflict)
Depends on: BRIEF-0132-A (C-01, C-02)

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/db.py` -> `IS_SANDBOX` (C-01), from brief A.
- `src/world_engine/sandbox.py` -> `SANDBOX_MARKER`, `SandboxOnly`,
  `require_sandbox` (C-02), from brief A.
- `src/world_engine/cockpit/day_runner.py:20` -> `from ..db import
  engine`; l.78-105 `run_day` as R-08 below; l.159 the one
  `threading.Thread(`.
- `src/world_engine/cockpit/routes/mutations.py:606-607` ->
  `def _approve_apply_and_commit(mut: ProposedMutation, db: Session, now:
  datetime, call: Optional[ReviewCall] = None) -> dict:`; l.687
  `def _append_note(existing, note)`.
- `src/world_engine/cockpit/skill_progress.py:103-104` -> the lazy import
  and the three-argument call.
- `src/world_engine/models/pipeline.py` -> `ProposedMutation` has
  `pass_play_id`, `status`, `creator_notes`, `proposed_at`,
  `reviewed_at`, `applied_at`, no `created_at`; `mutation_review.via IN
  ('unit','batch')`.
- `tooling/verify/checks/review_recording.py:178-182` -> `_relation(ids,
  delta=5, with_b=True)`.
- `.claude/rules/day-chain.md` -> six `paths:` globs, INV-70 and INV-71
  only; the highest live invariant id in the corpus is INV-71.
- CLAUDE.md l.37-39 « Creator control is structural » bullet; l.198-202
  INV-14 holding « never auto-applied ».

## Facts carried

### R-08 — `cockpit/day_runner.py`
Finding: module imports `from ..db import engine` (l.20), no module-level
import naming `routes`; `run_day(batch_id)` (l.78-105): imports
`from .routes import day as _day` inside the function (l.81), opens
`with Session(engine) as db:`, returns None when the day is missing or not
`submitted`/`resolving` (l.88-89), runs `_day.plan_day` then, when the day
is `resolving`, `_day.resolve_day(batch_id, db)` (l.96-98), inside a
`try` whose `except Exception` rolls back and returns
`_record_failure(batch_id, stage, exc)` (l.99-102); `return None` (l.103);
`finally: _STATE["running"] = None`. One `threading.Thread(...,
name="day-runner", daemon=True)` (l.159).
Consequence: the auto-apply runs after `resolve_day` returns, OUTSIDE
that `try`, in its own `try` that only logs: a failure there must never
write a day failure (it would turn a resolved day `flagged`, R-09).

### R-09 — the resolved day (the part this brief uses)
Finding: `_finalize_resolution` sets `pass_play.status = "resolved"` and
commits, the day's `ProposedMutation` rows included
(`cockpit/routes/day.py:789, 805`). `write_day_run_failure` turns the day
`flagged`. `pending_proposals` counts the day's proposals in
`("proposed", "approved")`; publication refuses while it is > 0.
Consequence: an auto-apply failure leaves rows `approved`, which keeps
publication refused: P1 and C1 as they stand.

### R-10 — `_approve_apply_and_commit`
Finding: `_approve_apply_and_commit(mut, db, now, call=None)`: inside
`db.begin_nested()` runs `_apply_mutation`; success -> `status =
"applied"`, `applied_at = now`, `db.add(mut)`, `record_review` only when
`call` is not None, `db.commit()`; any exception -> `status = "approved"`,
`creator_notes` gains `[apply error] <message>`, commit; returns
`{"status": ...}`. Docstring: « None for an auto-applied `skill_progress`
(INV-15), which nobody reviewed ». `approve_mutation` sets
`mut.reviewed_at = now` before calling it (l.675-681).
`_append_note(existing, note)` (l.687) joins with a newline and strips.
Consequence: C-03 calls it with three arguments; it sets `reviewed_at`
and appends the marker itself, with no `db.add` of its own.

### R-11 — precedent and gate of the auto-apply shape
Finding: `skill_progress` builds a `ProposedMutation`, then
`from .routes.mutations import _approve_apply_and_commit` (lazy, l.103)
and `_approve_apply_and_commit(mut, db, datetime.now(UTC))` (l.104).
RD3's implementation applies a `relation_change` that way and requires
`applied` and zero `mutation_review` rows. Its fixture builds world
« Suivi », characters Brakk (player) and Odo (npc), faction Garde, a
ledger line, and `_relation(ids, delta=5, with_b=True)` = `{"entity_a_id":
brakk, "intensity_delta": delta, "relation_type": "trust"}` plus
`"entity_b_id": odo` when `with_b`; without `entity_b_id` the apply fails
(RD3). RD5 counts `record_review(` in `routes/mutations.py` (eight).
Consequence: the lazy import and the three-argument call;
`routes/mutations.py` is not edited (RD5 stays true).

### R-12 — what a day proposes
Finding: rows with `pass_play_id` set: `agenda_step_change`,
`knowledge_change`, `new_knowledge`, `event_creation`, `entity_creation`,
and `quest_offer_creation` when a quest request carries a day.
`entity_creation` is short-circuited by
`_approve_entity_creation_shortcircuit` (l.559) before
`_approve_apply_and_commit`, to be realized in Création. The step roll's
skill point is granted by the `agenda_step_change` applier itself
(`cockpit/mutations.py:830`).
Consequence: `entity_creation` and `quest_offer_creation` are skipped;
everything else goes through the helper.

### R-14 — `mutation_review.via`
Finding: `CHECK via IN ('unit','batch')`.
Consequence: no review is recorded; the marker in `creator_notes` tells
an auto-applied row from a reviewed one. No migration.

### R-15 — write sites
Finding: `proposed_mutation` is not a canon table; a write site is a
`.add()`/`.delete()` or a writing `execute` on a Session receiver.
Consequence: `day_sandbox.py` sets attributes only.

### R-16 — `day_chain_world.py` (INV-71)
Finding: day modules are every `src/world_engine/day_*.py` and
`src/world_engine/cockpit/day_*.py`; none may hold `World.is_active`,
`_world_id(`, `active_world_id(`, `_player_character` or
`resolve_active_pc`.
Consequence: `cockpit/day_sandbox.py` is a day module and holds none.

### R-17 — `day_runs.py` check (DR2, DR7)
Finding: `_fresh_engine()` sets `WORLD_ENGINE_DATABASE_URL` to a temp file
and `WORLD_ENGINE_ENV` default `test` before importing; DR2 swaps
`routes.day.plan_day` / `resolve_day` for stubs and restores them in
`finally`; DR7 requires no module-level import naming `routes` in
`day_runner.py`, exactly one `threading.Thread(` and no `print(`.
Consequence: in a check `db.IS_SANDBOX` is False; this brief's check swaps
`world_engine.db.IS_SANDBOX` and `cockpit.day_sandbox.auto_apply_day`, both
read at call time.

### R-18 — rule file and CLAUDE.md contract
Finding: day-chain.md's `paths:` lists six globs, among them
`src/world_engine/cockpit/day_*.py`; it holds INV-70 and INV-71. Live plus
retired ids must be exactly INV-01 to the highest. A rule file's budget is
4 000 characters (day-chain.md 1 090 bytes); CLAUDE.md 22 000 (20 935 now,
plus brief A's few); 100-character lines; every `paths:` glob must match a
file; an invariant ends with `-- enforced by <check>.py` naming an
existing check, or `[no check]`.
Consequence: INV-72 is added with its check in the same commit.

## Contracts

### C-02 — `world_engine/sandbox.py` (consumed; produced by A)
`SANDBOX_MARKER = "sandbox-auto"`; `class SandboxOnly(RuntimeError)`;
`require_sandbox() -> None` raises `SandboxOnly(SANDBOX_ONLY_MESSAGE)`
unless `_dbmod.IS_SANDBOX` (read at call time).

### C-03 — `cockpit/day_sandbox.py` (produced here)
- `AUTO_SKIPPED_TYPES: tuple[str, ...] = ("entity_creation",
  "quest_offer_creation")`.
- `auto_apply_day(db: Session, pass_play_id: str) -> dict`: first
  statement `require_sandbox()` (C-02); selects the `ProposedMutation`
  rows with `pass_play_id == pass_play_id` and `status == "proposed"`,
  ordered by `(proposed_at, id)`; for each whose `mutation_type` is in
  `AUTO_SKIPPED_TYPES`: counted in `left`, untouched; else
  `now = datetime.now(UTC)`, `mut.reviewed_at = now`, `mut.creator_notes
  = _append_note(mut.creator_notes, SANDBOX_MARKER)`, then
  `_approve_apply_and_commit(mut, db, now)` (three arguments, lazy import
  from `.routes.mutations` inside the function); its `status` answer
  `applied` counts in `applied`, anything else in `needs_attention`.
  Returns `{"applied": int, "needs_attention": int, "left": int}`.
- Never calls `record_review`, never builds a `ReviewCall`, never calls
  `_apply_mutation` directly, never `db.add`.
Error cases: `SandboxOnly` before any read when not in the sandbox.

### C-04 — the worker's call (produced here)
In `run_day`, after the `try`/`except` of the plan and resolve stages and
only when they returned no failure and the stage `resolve` ran
successfully: `if _dbmod.IS_SANDBOX:` then, in its own `try`, `from . import
day_sandbox as _sandbox` and `_sandbox.auto_apply_day(db, <the day's
pass_play id>)` with the same `Session`; `except Exception` logs
`_log.exception(...)` and nothing else (no failure row, no rollback of the
resolved day). `run_day`'s return values are unchanged.

## Context

Brief A gave the engine a sandbox environment. Here the sandbox starts to
behave differently: once the worker has resolved a day, the day's
proposals apply themselves, the way the review button would apply them,
so Nia reads a day whose consequences are already in the world
(TICKET-0132, F1). It is the exception to « Creator control is
structural » that Nia named, valid in the sandbox only: INV-72.

## Scope IN

1. New `src/world_engine/cockpit/day_sandbox.py`: C-03 exactly. Module
   docstring, first sentence: « In the sandbox only, a resolved day's
   proposals apply themselves through the review button's own path, with
   no review recorded (TICKET-0132, F1, P1; INV-72). » It states that
   `entity_creation` waits for Création and `quest_offer_creation` for the
   creator's confirmation of its secret flags (INV-63), and that a failed
   apply is left `approved` with its error, as the button leaves it.
   Imports: `datetime`, `UTC`, `Session`, `select`, `ProposedMutation`
   from `..models`, `SANDBOX_MARKER` and `require_sandbox` from
   `..sandbox`; `_approve_apply_and_commit` and `_append_note` imported
   lazily inside `auto_apply_day` from `.routes.mutations`.
2. `src/world_engine/cockpit/day_runner.py`, C-04:
   - module level: `from .. import db as _dbmod` beside `from ..db import
     engine` (l.20);
   - a new function `_auto_apply(db: Session, pass_play_id: str) -> None`:
     docstring « The sandbox's auto-apply of a resolved day (INV-72);
     never a day failure. »; body: `from . import day_sandbox as _sandbox`,
     then `try: db.expire_all(); _sandbox.auto_apply_day(db,
     pass_play_id)` / `except Exception: _log.exception("day_runner:
     auto-apply of day %s failed", pass_play_id)`;
   - in `run_day`, inside the `with Session(engine) as db:` block: a local
     `resolved = False` before the inner `try`; `resolved = True` on the
     line after `_day.resolve_day(batch_id, db)`; after the inner
     `try`/`except` (which still returns on failure), `if resolved and
     _dbmod.IS_SANDBOX: _auto_apply(db, pass_play.id)`; then the existing
     `return None`.
   - The module docstring gains one sentence: « In the sandbox, a resolved
     day's proposals then apply themselves (`day_sandbox`, INV-72). »
3. `.claude/rules/day-chain.md`:
   - `paths:` gains `  - "src/world_engine/sandbox.py"` (exists since A;
     `cockpit/day_sandbox.py` is already matched by
     `src/world_engine/cockpit/day_*.py`);
   - the opening paragraph gains: « In the sandbox, a resolved day's
     proposals apply themselves. »;
   - after INV-71, verbatim (each line under 100 characters):
     ```
     - **INV-72** Only the sandbox applies a day's proposals unreviewed:
       `day_sandbox.auto_apply_day` starts with `require_sandbox()`
       (`db.IS_SANDBOX`: `WORLD_ENGINE_ENV=sandbox`, never with
       `WORLD_ENGINE_DATABASE_URL`) and applies that day's `proposed` rows
       through `_approve_apply_and_commit` with no review, never an
       `entity_creation` nor a `quest_offer_creation`; the day worker calls
       it only after a resolution, only when `db.IS_SANDBOX`, and its
       failure is never a day failure. -- enforced by `sandbox_apply.py`
     ```
4. CLAUDE.md:
   - the « Creator control is structural » bullet (l.37-39) becomes,
     verbatim:
     ```
     - **Creator control is structural.** Nothing mutates world state without
       passing through `proposed_mutation` and explicit creator approval. Dialogue
       is free; its consequences are not. The sandbox alone applies a day's
       proposals unreviewed (INV-72).
     ```
   - INV-14 (l.198-202): `never auto-applied.` becomes `never auto-applied
     outside the sandbox (INV-72).`, re-wrapped under 100 characters, the
     rest of the bullet unchanged.
5. New check `tooling/verify/checks/sandbox_apply.py`, docstring first
   sentence « G1 check for TICKET-0132 (BRIEF-0132-B) -- only the sandbox
   applies a day's proposals unreviewed (INV-72). » and « INV-72's
   enforcing check. », fresh temp DB as `day_runs.py:_fresh_engine`, the
   worker thread never started, every swapped name restored in `finally`:
   - SA1 -- refusal: with `world_engine.db.IS_SANDBOX` False,
     `auto_apply_day(db, <day>)` raises `SandboxOnly`; every proposal of
     the fixture keeps its status and `creator_notes`.
   - SA2 -- apply: fixture world with Brakk (player) and Odo (npc), built
     as `review_recording.py:_fixture` builds its characters; a game
     session, a batch and a `pass_play` of Brakk, status `resolved`; the
     day's proposals, in this `proposed_at` order: `ok` (`relation_change`,
     `_relation`-shaped payload with `entity_b_id`), `broken` (the same
     without `entity_b_id`), `germ` (`entity_creation`, payload `{"name":
     "Inconnu"}`), `offer` (`quest_offer_creation`, payload `{}`),
     `done` (`relation_change`, status `rejected`); plus `other` (a
     `proposed` `relation_change` of a second day) and `talk` (a
     `proposed` `relation_change` with `source_type="conversation"` and no
     day). With `IS_SANDBOX` True: answer `{"applied": 1,
     "needs_attention": 1, "left": 2}`; `ok` `applied`, `applied_at` and
     `reviewed_at` set, a `creator_notes` line equal to `sandbox-auto`;
     `broken` `approved`, notes holding `[apply error]` and a
     `sandbox-auto` line; `germ`, `offer` `proposed`, notes None; `done`,
     `other`, `talk` unchanged; zero `mutation_review` rows in the world; a
     `relation` row between Brakk and Odo exists. A second call answers
     `{"applied": 0, "needs_attention": 0, "left": 2}`.
   - SA3 -- the worker, `run_day` with `routes.day.plan_day` /
     `resolve_day` swapped as DR2 does and `cockpit.day_sandbox.auto_apply_day`
     swapped for a recorder; the resolve stub sets the day `resolved` and
     commits. Rows of the lot's worker table: not sandbox, both ok -> the
     recorder never called, no failure row; sandbox, both ok -> called
     once with the day's `pass_play` id, no failure row, `run_day` None;
     sandbox, the plan stub raises 409 -> not called, one failure row
     (plan); sandbox, the resolve stub raises 422 -> not called, one row
     (resolve); sandbox, the recorder raises `RuntimeError` -> `run_day`
     None, no failure row, the day `resolved`; sandbox, a `resolved` day
     handed to `run_day` -> not called.
   - SA4 -- static (code tokens, strings and comments dropped):
     `cockpit/day_runner.py` holds exactly one `auto_apply_day(`, inside
     `_auto_apply`; `_auto_apply(` is called once, inside an `If` whose
     test names `IS_SANDBOX`, at a line after `resolve_day(`, and not inside
     the `Try` that holds `resolve_day(`. Under `src/`, `auto_apply_day` is
     named only in `day_sandbox.py` and `day_runner.py`. In
     `day_sandbox.py`: `AUTO_SKIPPED_TYPES == ("entity_creation",
     "quest_offer_creation")`; the first statement of `auto_apply_day`
     after its docstring is the call `require_sandbox()`; exactly one
     `_approve_apply_and_commit(` call, with three positional arguments and
     no keyword; no `record_review`, `ReviewCall`, `_apply_mutation(` nor
     `.add(`.
   - Fail-closed as `.claude/rules/verify-checks.md`.
6. Regenerate `tooling/standards/FILE_MAP.md`.

## Scope OUT

- `cockpit/routes/mutations.py`: untouched (RD5 counts its
  `record_review(` calls). No `via='sandbox'`, no migration (R-14).
- Applying `entity_creation` or `quest_offer_creation` automatically
  (P1; INV-63).
- Auto-applying outside the day chain: conversations, the tick, the
  analyzers. Only a day's rows.
- Retrying `approved` rows: a failed apply stays for the creator, as the
  button leaves it.
- Snapshots before the day (H1): TICKET-0134.
- The Atelier and its reads: briefs C and D.

## Invariants to defend

- « Creator control is structural » and INV-14: this brief is their named
  exception; it must hold ONLY in the sandbox (SA1, SA3's first row,
  SA4). Any path that could run it with `IS_SANDBOX` False is a STOP.
- INV-15: `skill_progress` keeps its own auto-apply; nothing here touches
  it.
- INV-63: a `quest_offer_creation` never applies without the creator's
  flags -- it is skipped.
- INV-71: `day_sandbox.py` takes the day's pass_play id; no active-world
  read.
- INV-11: the auto-apply runs after the resolution's commit, in the
  worker's session; the helper commits per row.

## Decision rights

STOP: an anchor above does not hold; `ok` (a pass_play-sourced
`relation_change` with both entities) fails to apply for a reason other
than a missing entity; `review_recording.py`, `day_runs.py`,
`day_chain_world.py` or `claude_md_contract.py` goes red and the fix would
need changing that check; the CLAUDE.md edit pushes it over its budget.
ADAPT: the `_fixture` of `review_recording.py` needs another column to
build a character in the current models -> follow what that check does,
report. A batch/day for the fixture is easier through `write_batch` /
`write_pass_play` (`writes`) than by constructing rows -> use the writers,
report.
REPORT-ONLY: other places where « auto-applied » appears in docs.

> Any finding not listed above that touches neither a CLAUDE.md invariant nor a
> `danger_class` of this ticket: resolve it by the most conservative option
> available, proceed, and report it. Any finding that touches an invariant or a
> `danger_class` is a STOP, whether or not it is listed.

## Done means

- [ ] `python tooling/verify/checks/sandbox_apply.py` -> PASS; named
      mutations, each then reverted: (SA1) delete the `require_sandbox()`
      call; (SA2) remove `"quest_offer_creation"` from
      `AUTO_SKIPPED_TYPES`; (SA3) move `_auto_apply(...)` inside the inner
      `try`, after `resolve_day`; (SA4) pass `call=None` as a keyword to
      `_approve_apply_and_commit`.
- [ ] `day_runs.py`, `day_chain_world.py`, `review_recording.py`,
      `claude_md_contract.py`, `single_canon_write.py`, `file_map.py`,
      `sandbox_env.py` -> PASS.
- [ ] Live, sandbox cockpit (brief A's procedure), Aestia: declare a day
      from Journée; once resolved, Création's queue holds none of its
      proposals but its `entity_creation` ones; a knowledge or relation it
      proposed shows in Création. Prod's cockpit, same day declared there,
      still queues everything.
- [ ] `/review-step` then `/close-step` (no schema change).

## Docs to update

- `.claude/rules/day-chain.md` and CLAUDE.md (Scope IN 3, 4).
- `FILE_MAP.md` (Scope IN 6).
- `ARCHITECTURE_DECISIONS.md`: written in D for the whole ticket.
