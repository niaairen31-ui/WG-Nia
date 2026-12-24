<!-- slug: impossible-action -->
# BRIEF 0134-D — "« Déclarer une action impossible », and the missing rule in « Suivi »"

Lot: LOT-0134-replay-day.md (authoritative on conflict)
Depends on: BRIEF-0134-B
Patch: tooling/briefs/BRIEF-0134-D-impossible-action.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/desk_kinds.py` -> eight `DeskKind`, the last `personnage_rattacher`.
- `src/world_engine/desk_agent.py` -> `passage_kind`; the dispatch dict of `run`.
- `src/world_engine/desk_ticket.py` -> `TITLES` holds `regle_manquante`.
- `tooling/verify/checks/world_premise.py` -> `PLAYER` (18).

## Facts carried

### R-04 — the blocked band
Opened: `day_resolve.py` `BLOCKED_BAND`, `_append_blocked_step`, `freeze_facts`; `day_narration.py` `_render_fact_sheet`; `day_mutations.py` `_step_action`, `_emit_new_knowledge`.
Finding: A blocked step is an outcome without a roll; the narrator reads `blocked_detail` after « Le personnage n'a pas pu l'entreprendre : »; `_step_action` gives None, and `_emit_new_knowledge` reads `requirement_verdicts` only.
Consequence: A forced block needs a note and empty verdicts: it is narrated and proposes nothing.

### R-05 — passages and steps
Opened: `day_narration.py` `assemble_beats`, `BAND_MARKERS`; `atelier_reads.py` `passages`.
Finding: One text per step, each opened by its band marker; a passage is a blank-line block, so a step may run over several.
Consequence: The step of a passage is the count of markers up to it, less one. A narrative without a marker (veto at zero) has no step.

### R-08 — the desk's one door
Opened: `cockpit/desk_apply.py` `accept`, `_same_fact`, `_approved_germ`; `checks/desk_apply.py` DP1.
Finding: `accept` commits the journal first and last, catches every failure and leaves the proposal `proposed` with its reason; `_same_fact` compares the fact's text; DP1 names the importers of `desk_apply`.
Consequence: A replay calls `accept` again on new rows and reads their status. DP1 names one importer more.

### R-11 — prompts
Opened: `prompt_registry.py`; `scripts/seed_pilot.py` `DESK_PROMPT_HEADS`; `checks/world_premise.py` WP1.
Finding: One `PromptSpec` per seeded usage; every usage is in one of three literal tuples.
Consequence: `desk_rule` joins the `player` tuple (its reason reaches the narrative, so no creator premise): 19.

## Contracts

### C-06 — the ninth kind, `action_impossible`
Produced by: D   Consumed by: E, F
Payload `{position, reason}`; `before_text` the step's objective; accepting it returns None and changes nothing. A comment read so also writes one `regle_manquante` card. `comment_dict` gains `card_nature`.

## Context

The desk learns the request Nia gave as her first example. Accepted, it waits for the replay of brief E.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0134-D-impossible-action.patch`.
   It holds:
   - `scripts/apply_ticket_0134_desk_rule_prompt.py` (new); `scripts/desk_prompts.py`, `scripts/seed_pilot.py` (edited)
   - `src/world_engine/desk_agent.py`, `desk_day.py`, `desk_kinds.py`, `desk_questions.py`, `desk_reads.py`, `desk_ticket.py`, `desk_writer.py`, `prompt_registry.py`, `cockpit/desk_apply.py` (edited)
   - `tooling/bench/desk_comments_fr.json` (one label changed, two comments added)
   - `tooling/verify/checks/desk_agent.py`, `desk_apply.py`, `desk_cards.py`, `desk_journal.py`, `world_premise.py` (edited)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - The kind, its step found by code from the passage, its reason written by the prompt `desk_rule`, its card. An action already blocked, or a narrative without steps, is said so.
   - « Accepter » on it changes nothing in the world.
   - The text to paste has its own frame for a missing rule.
   - DJ5 is back to equality: the list and the CHECK hold the same nine kinds.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- Enforcing the missing rule: each card opens its own ticket.
- Blocking the same action on the next days.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-74: reading a comment writes the journal alone; the kind has its `APPLIERS` entry.
- INV-19: `desk_rule` is registered, seeded and called at one site.
- INV-02: the premise is the `player` one, the reason reaching the narrative.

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

- [ ] PASS, under `tooling/verify/checks/`: `desk_agent.py`, `desk_apply.py`, `desk_journal.py`, `desk_cards.py`, `desk_decisions.py`, `desk_ui.py`, `prompt_registry.py`, `world_premise.py`, `import_cycle.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `desk_day.py`: `opened - 1` -> `number - 1` in `step_of` -> DA3 red.
      - `desk_agent.py`: `nature="nouvelle_sorte"` for the rule -> DA3 red.
      - `desk_agent.py`: drop the `is_blocked` test -> DA4 red.
      - `desk_apply.py`: drop the `action_impossible` entry -> DP1 red.
      - `desk_ticket.py`: `FRAMES["nouvelle_sorte"]` always -> DC3 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      red only on the ticket's checks a later brief creates, if at all.
- [ ] Live: None: the page comes with F.
- [ ] `/review-step` then `/close-step`.

## Docs to update

`FILE_MAP.md` regenerated.
