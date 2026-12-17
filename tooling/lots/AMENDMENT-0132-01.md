# AMENDMENT-0132-01 — INV-14's check names the sandbox's auto-apply

Ticket: TICKET-0132. Lot: LOT-0132-sandbox-atelier.md. Brief in flight:
BRIEF-0132-B (stopped before its commit, work uncommitted on
`ticket/0132`). Decided by Nia in the chat, 2026-12-17: option 1.

## What deviated

The lot RECON never opened `tooling/verify/checks/proposal_producers.py`,
INV-14's enforcing check. Its rule PP3 refuses any module outside
`cockpit/routes/mutations.py` that calls `_approve_apply_and_commit` or
`_apply_mutation`, unless that module writes a producer of kind `auto`
(`skill_progress`'s case). `cockpit/day_sandbox.py` (C-03) builds no
proposal: it applies rows the day's producers wrote, so it has no producer
to register. B's executor stopped there, as the brief required: B's
STOP list forbids changing an invariant's check, and gate (e) of the lot
had not named this check among the gates merely passed.

## New finding (appended to the lot RECON)

### R-28 — `proposal_producers.py` PP3
Opened: `tooling/verify/checks/proposal_producers.py:1-24` (law) and
`:129-150` (`check_pp3`, implementation).
Finding: `auto_modules` is the set of files holding a `ProposedMutation(`
whose producer's kind is `auto`; for every module of the package, `path
== ROUTES or path in auto_modules` is skipped, else a call (by `Name` or
`Attribute`) to `_approve_apply_and_commit` or `_apply_mutation` fails
« PP3: <path> applies a proposal itself ». No other exemption exists.
Consequence: INV-72's applier must be named in PP3 as the one
non-producing module allowed to apply, and only while it starts with
`require_sandbox()`.

## Amended contracts and rules

C-03 is unchanged. Gate (e) of the lot gains, under « Passed »:
`proposal_producers.py` PP3 <- `cockpit/day_sandbox.py`, named in PP3 as
INV-72's applier (this amendment).

## Added to BRIEF-0132-B's Scope IN (same commit as the rest of B)

7. `tooling/verify/checks/proposal_producers.py`:
   - module level, beside `ROUTES` and `DAY_EVENTS`:
     `SANDBOX_APPLIER = PKG / "cockpit" / "day_sandbox.py"`;
   - in `check_pp3`, the exemption loop skips `path == SANDBOX_APPLIER`
     only after proving it is INV-72's applier: the file exists, and its
     function `auto_apply_day`'s first statement after the docstring is the
     call `require_sandbox()`. A missing file, a missing function or
     another first statement is a FAILURE « PP3: day_sandbox.py is not
     INV-72's applier » (never a silent skip), and the module is then
     checked like any other;
   - PP3's docstring paragraph becomes, verbatim:
     ```
     PP3 -- never auto-applied (AST). Every `ProposedMutation(...)` whose
        producer is of kind `engine` or `model` passes no `status=` other than
        `"proposed"`; outside `cockpit/routes/mutations.py`, only the modules
        writing an `auto` producer call `_approve_apply_and_commit` or
        `_apply_mutation`, and `cockpit/day_sandbox.py`, INV-72's named
        exception, whose `auto_apply_day` must start with `require_sandbox()`
        (TICKET-0132, AMENDMENT-0132-01).
     ```
8. CLAUDE.md INV-15: `` `skill_progress` is the one live auto-applied
   mutation: `` becomes `` `skill_progress` is the one live auto-applied
   mutation outside the sandbox (INV-72): ``, re-wrapped under 100
   characters, the rest of the bullet unchanged.

## Added to BRIEF-0132-B's Done means

- [ ] `proposal_producers.py` -> PASS, and `skill_progression.py` -> PASS.
- [ ] Named mutation for the exemption, then reverted: delete the
      `require_sandbox()` call in `auto_apply_day` -> both
      `proposal_producers.py` (PP3) and `sandbox_apply.py` (SA1, SA4) red.
- [ ] The SA3 mutation already run is recorded as caught by SA4's static
      rule (`_auto_apply` swallows its own error, so SA3's behaviour rows
      cannot see the move); no rule changes for it.

## Header and ticket

- LOT-0132-sandbox-atelier.md: R-28 appended to the RECON, the gate (e)
  line above, and under « ## Amendments »: `AMENDMENT-0132-01 -- INV-14's
  check (PP3) names cockpit/day_sandbox.py as INV-72's applier; INV-15
  reworded. Briefs touched: B. Gates re-run: proposal_producers,
  sandbox_apply, skill_progression, claude_md_contract.`
- TICKET-0132: the Machine-checkable item of INV-72 gains a second arrow
  `-> verify/checks/proposal_producers.py`; one row in the Amendment log:
  `| AMENDMENT-0132-01 | B | PP3 (INV-14's check) refused day_sandbox.py; RECON missed proposal_producers.py | B (Scope IN 7-8, Done means) |`.
- `ARCHITECTURE_DECISIONS.md`: brief D's record gains, after « « Creator
  control is structural » and INV-14 name it. »: « PP3 of
  `proposal_producers.py` names `cockpit/day_sandbox.py` as the one
  non-producing module allowed to apply, while it starts with
  `require_sandbox()` (AMENDMENT-0132-01); INV-15 says « outside the
  sandbox ». » Brief D's embedded record is regenerated with that
  sentence before D is sent.

## Briefs touched

B (this commit). D only through its ADR text above. A, C: none.

## Gate checks re-run

(a) R-28 opened the declaring file (the check's implementation). (e) PP3
is now named among the gates passed, with its satisfying module. Run
before B's commit: `proposal_producers.py`, `sandbox_apply.py`,
`skill_progression.py`, `claude_md_contract.py`, `review_recording.py`,
`day_runs.py`, `day_chain_world.py`, `corpus_gate.py`.
