<!-- slug: lasting-beside-rewrite -->
# BRIEF 0137-D — "A rewrite that also says something lasting"

Lot: LOT-0137-npc-schedule.md (authoritative on conflict)
Depends on: C
Patch: tooling/briefs/BRIEF-0137-D-lasting-beside-rewrite.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `desk_agent.py` -> `passage_kind` calls `self.rewrite(self._passage_number(), "")`.
- `desk_agent.py` `rename` -> nothing refuses the name the fiche has.
- `scripts/desk_prompts.py` `DESK_PASSAGE_SYSTEM_PROMPT` -> « - Garde tout le reste : les événements, ».

## Facts carried

### R-07 — the desk's chain
Opened: `desk_kinds.py`, `desk_questions.py`, `desk_agent.py`, `desk_day.py`, `desk_writer.py` (whole); `checks/desk_agent.py`.
Finding: Nine kinds. Her answer is kept as a `desk_decision` and the run starts again from the first step; a proposal made before a question would be made twice. `passage` stops the chain after the rewrite. `renommer` excludes the fiche itself from `name_taken`, so a rename to the same name passes. `fait_modifier` describes « une habitude ».
Consequence: Every question of a kind comes before its proposal. A second correction beside a rewrite is worked out before the rewrite is proposed.

### R-10 — desk prompts
Opened: `scripts/desk_prompts.py`, `scripts/seed_pilot.py` `DESK_PROMPT_HEADS`, `prompt_registry.py`, `checks/world_premise.py`; `scripts/apply_ticket_0121_select_prompt.py`.
Finding: A head's text is written once by the seed; a change goes through `write_prompt_version`, fragment by fragment. Every usage is in the registry and in the regime list of `world_premise.py`. `desk_passage` says « Garde tout le reste ».
Consequence: One new head, `desk_occupation`; one fragment of `desk_passage`; one script for both.

### R-13 — the documents under contract
Opened: `checks/claude_md_contract.py`, `checks/decisions_index.py`; `.claude/rules/*.md`.
Finding: The highest invariant is INV-76. A decision header names its briefs with a lowercase letter.
Consequence: INV-77, in `day-chain.md`.

## Contracts

### C-05 — the payload of `horaire`
Produced by: C   Consumed by: C
`{entity_id, phases: [...], location_ids: [...], occupation: str | null}`; null keeps each moment's own. `before_text` is `slots_text` when proposed: another text on « Accepter » is a refusal.

## Context

« C'est le Chapin qui lui apporte sa nourriture » rewrote the passage and kept nothing in the fiches. The rewrite left the cereals beside the feed.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0137-D-lasting-beside-rewrite.patch`.
   It holds:
   - `tooling/verify/checks/desk_prompt_delivery.py` (new, PD1-PD4)
   - `desk_agent.py`, `desk_questions.py`, `desk_reads.py`, `scripts/desk_prompts.py`, `scripts/apply_ticket_0137_desk_prompts.py` (edited)
   - `checks/desk_agent.py` (DA4, DA8), `desk_apply.py`, `desk_decisions.py`
   - `tooling/standards/ARCHITECTURE_DECISIONS.md`
2. Regenerate what the patch leaves out: `python tooling/glue/gen_decisions_index.py`, `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - After « Réécrire un passage », one more choice: does the comment also change a fiche? That correction is proposed first and told to the rewrite.
   - When it fails, the rewrite is proposed all the same, and the reason shown.
   - A rename to the name the fiche already has is refused, with a reason.
   - The rewrite drops what the comment replaces.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- More than one lasting correction per comment.
- The decision prompt and the confidence floor.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-48: a prompt text changes by a new `prompt_version`, never in place.
- INV-74: as in brief C.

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

Never run a migration, `apply_ticket_0137_desk_prompts.py` or
`sandbox_copy.py` on Nia's files: the checks have their own.

## Done means

- [ ] PASS, under `tooling/verify/checks/`: `desk_agent.py`, `desk_apply.py`, `desk_decisions.py`, `desk_prompt_delivery.py`, `desk_replay.py`, `prompt_version.py`, `decisions_index.py`, `undefined_names.py`, `function_length.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `desk_agent.py` `rename`: `if after == before` becomes `if False` -> DA4 red.
      - `desk_agent.py` `passage_kind`: `self.rewrite(number, correction)` becomes `self.rewrite(number, "")` -> DA8 red.
      - `desk_agent.py` `passage_kind`: catch `LlmParseError` alone -> DA4 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      green.
- [ ] Live: the ticket's, all of it.
- [ ] `/review-step` then `/close-step`.

## Docs to update

`ARCHITECTURE_DECISIONS.md` (in the patch); `DECISIONS_INDEX.md`, `FILE_MAP.md` regenerated.
