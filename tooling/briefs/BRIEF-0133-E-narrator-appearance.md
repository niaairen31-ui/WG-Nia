<!-- slug: narrator-appearance -->
# BRIEF 0133-E — "The narrator knows what people look like"

Lot: LOT-0133-atelier-desk.md (authoritative on conflict)
Depends on: nothing in this lot; its patch is cut after D
Patch: tooling/briefs/BRIEF-0133-E-narrator-appearance.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/cockpit/routes/day.py` -> one `fact_sheet = freeze_facts(outcomes, concordance_result, batch, character, db)`.
- `src/world_engine/day_resolve.py` -> `FactSheet` ends with `authorised_names`.
- `src/world_engine/day_narration.py` -> `_render_fact_sheet` appends « Personnes et lieux SANS nom résolu ».

## Facts carried

### R-13 — the fact sheet
Opened: `day_resolve.py:128-168, 478-546`; `day_narration.py:95-121`; `writes/pipeline.py:141`.
Finding: `FactSheet` holds names only, no description; `_render_fact_sheet` writes what the narrator reads; `read_latest_resolution(pass_play)["fact_sheet"]` gives `npcs` and `locations` as `{id, name}`.
Consequence: I1 adds `appearances`; the desk reads the day's people there, never through `pass_play.history`.

### R-14 — the judge
Opened: `day_narration_guard.py:147-245`.
Finding: A proper name outside `authorised_names` is rejected; `extract_names` is public.
Consequence: A name written in a known outfit is authorised with it.

### R-15 — `resolve_day`
Opened: `cockpit/routes/day.py:857`; `function_length.py`.
Finding: 77 lines of 80.
Consequence: The call wraps `freeze_facts` on the same line.

### R-16 — what a character knows
Opened: `facet_reads.py:118-140`.
Finding: `known_facts_of` excludes creator-only facts with no override and gives the text as the perceiver knows it.
Consequence: I1 reads through it alone (INV-01, INV-02).

## Contracts

### C-10 — appearances
Produced by: E   Consumed by: —
`with_appearances(db, fact_sheet, character_id) -> FactSheet`; `FactSheet.appearances: tuple[tuple[str, str], ...] = ()`.

## Context

I1: without this, a corrected cape is right on the fiche and blue again in the next day's narrative. It changes prod's days too, as Nia chose.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0133-E-narrator-appearance.patch`.
   It holds:
   - `src/world_engine/cockpit/routes/day.py` (edited)
   - `src/world_engine/day_appearance.py` (new)
   - `src/world_engine/day_narration.py` (edited)
   - `src/world_engine/day_resolve.py` (edited)
   - `tooling/verify/checks/day_appearance.py` (new)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - `day_appearance.py`: C-10, `physique` then `tenue`, as the character knows them, 400 characters at most; their names are authorised.
   - `FactSheet.appearances`, rendered by `_render_fact_sheet`, kept by `fact_sheet_dict`.
   - `resolve_day` wraps `freeze_facts`.
   - Check `day_appearance.py`.
4. Prove the check by the mutations of « Done means », each reverted.

## Scope OUT

- The `day_narration` prompt text: untouched.
- Places' descriptions; `description` facts of people.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-01, INV-02: read through `known_facts_of` alone.
- INV-71: the character comes from the day.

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

- [ ] PASS, under `tooling/verify/checks/`: `day_appearance.py`, `day_narration.py`, `day_narration_beats.py`, `day_chain_world.py`, `journee_inquiry.py`,
      `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `day_appearance.py`: `perceiver_id=entity_id` -> AP1 red.
      - `day_appearance.py`: keep `authorised_names` as it was -> AP2 red.
- [ ] `corpus_gate.py` is red only on the ticket's checks a later brief
      creates, if at all.
- [ ] Live: The ticket's item 3, at the end.
- [ ] `/review-step` then `/close-step` (no schema change).

## Docs to update

`FILE_MAP.md` regenerated.
