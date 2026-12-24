<!-- slug: desk-agent -->
# BRIEF 0133-C — "The agent that reads a comment"

Lot: LOT-0133-atelier-desk.md (authoritative on conflict)
Depends on: BRIEF-0133-A, BRIEF-0133-B
Patch: tooling/briefs/BRIEF-0133-C-desk-agent.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/prompt_registry.py` -> the `"world_tick"` entry once, no `desk_` usage.
- `tooling/verify/checks/world_premise.py` -> the literals end with `"quest_trial"`, `"creation_design"`, `"day_mention_choice"`.
- `src/world_engine/writes/pipeline.py` -> `read_latest_resolution(pass_play)`.
- `src/world_engine/lore_write_draft.py` -> `named_entity_ids(db, world_id, statement)`.

## Facts carried

### R-06 — prompts
Opened: `prompt_registry.py:40-70`; `prompt_load.py`; `prompt_call.py`; `checks/prompt_registry.py`; `checks/world_premise.py` WP1, WP3.
Finding: Registry keys equal the usages seeded in `seed_pilot.py` (regex on `usage="..."`); each call site is `path:function`; every usage is in one of three literal premise tuples (14/17/18 before this lot). `prompt_load.load` gives the effective model, default `AUTHOR_MODEL`. `call_json` takes the caller's `chat`.
Consequence: Five usages: `desk_fact` creator, `desk_passage` player, `desk_decision`, `desk_name`, `desk_card` none (15/18/21).

### R-12 — the passages
Opened: `atelier_reads.py:72-79`; `day_narration.py:124-147`.
Finding: A passage is a blank-line-separated block, its band marker first.
Consequence: A rewrite must stay one block and get its marker back from code, or the numbers shift.

### R-13 — the fact sheet
Opened: `day_resolve.py:128-168, 478-546`; `day_narration.py:95-121`; `writes/pipeline.py:141`.
Finding: `FactSheet` holds names only, no description; `_render_fact_sheet` writes what the narrator reads; `read_latest_resolution(pass_play)["fact_sheet"]` gives `npcs` and `locations` as `{id, name}`.
Consequence: I1 adds `appearances`; the desk reads the day's people there, never through `pass_play.history`.

## Contracts

### C-02 — one decision, `decision_client.py`
Produced by: A   Consumed by: C
`decide(question, state, *, model, system_prompt, user_template, chat=None, post=None) -> Decision(choice, confidence, ranked, engine)`; `choice` is always an option's key, `ranked` every key, likeliest first. `engine_for(model)`: `systemone` for `nimble`, `tev1`, `clef-flash`, `clef`, else `chat` with a JSON schema (confidence 1.0 or 0.0). Raises `DecisionError`, `LlmParseError`, `OllamaError`.

### C-03 — the questions, `desk_questions.py`
Produced by: A   Consumed by: C
Builders return a `Question`, or a `Coded(question, values)` whose `resolve(key)` gives the `Candidate(value, label)` back; `NONE_KEY = "aucun"`; at most 25 candidates. The model never sees a `value`. `ASKED_FR`: the step as asked to the creator.

### C-04 — the journal, `journal_db.py`, `models/journal.py`, `writes/journal.py`
Produced by: B   Consumed by: C, D, G
`journal_path()`, `journal_exists()`, `ensure_journal()`, `open_journal()` (context manager), `get_journal` (FastAPI). Six tables (`desk-journal-schema.md`). Writers are commit-free; `sweep_interrupted(jdb)` at the sandbox's start.

### C-05 — the agent, `desk_agent.py`
Produced by: C   Consumed by: D
`run_comment(db, jdb, comment, day, draft_character) -> None`: sets the comment's status (`question`, `ready`, `failed` with a reason), commits the journal, never writes `db`. `propose_character(jdb, day, answer, *, comment_id, mutation_id, location_id)`; `name_taken(db, world_id, name, entity_id)`. `desk_day(db, jdb, pass_play) -> DeskDay`.

### C-06 — a proposal's payload, by kind
Produced by: C   Consumed by: D
`passage {number, text}`; `fait_modifier {fact_id, content}`; `fait_ajouter {entity_id or None, facet, content}`; `fait_retirer {fact_id}`; `renommer {entity_id, name}`; `relation {entity_a_id, entity_b_id, type, intensity}`; `personnage_creer {draft, mutation_id or None, location_id or None}`; `personnage_rattacher {mutation_id, entity_id}`. `before_text` of a fact is its text when proposed: « Accepter » compares it.

## Context

E1′: the model picks, code judges, a writing model gives the words. The run keeps every decision, so Nia's answer to a question resumes it without asking the rest again.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0133-C-desk-agent.patch`.
   It holds:
   - `scripts/apply_ticket_0133_desk_prompts.py` (new)
   - `scripts/seed_pilot.py` (edited)
   - `src/world_engine/desk_agent.py` (new)
   - `src/world_engine/desk_day.py` (new)
   - `src/world_engine/desk_reads.py` (new)
   - `src/world_engine/desk_writer.py` (new)
   - `src/world_engine/prompt_registry.py` (edited)
   - `tooling/verify/checks/desk_agent.py` (new)
   - `tooling/verify/checks/world_premise.py` (edited)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - `desk_day.py`: the day, its people, its candidates. `desk_reads.py`: what the page shows.
   - `desk_writer.py`: the passage, the fact, the name, the card.
   - `desk_agent.py`: the chain of LOT gate (b).
   - Five usages in `prompt_registry.py`, seeded by `seed_pilot.py`, delivered by `scripts/apply_ticket_0133_desk_prompts.py`; `world_premise.py`'s literals, 15/18/21.
   - Check `desk_agent.py`, whose fixture D reuses.
4. Prove the check by the mutations of « Done means », each reverted.

## Scope OUT

- Applying anything, any route: D.
- The `regle_manquante` card: 0134.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-22: facts are named by code, resolved by code.
- INV-19, INV-47, INV-65: the model and the premise go through the registry.
- INV-01: candidates and facts are read through `facet_reads`, creator-only facts excluded.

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

- [ ] PASS, under `tooling/verify/checks/`: `desk_agent.py`, `world_premise.py`, `prompt_registry.py`, `prompt_lean.py`, `prompt_version.py`,
      `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `desk_agent.py`: `asked = False` -> DA2 red.
      - `desk_agent.py`: `if stale:` alone before the rewrite -> DA2 red.
      - `desk_writer.py`: `return body` in `clean_passage` -> DA1 red.
- [ ] `corpus_gate.py` is red only on the ticket's checks a later brief
      creates, if at all.
- [ ] Live: None: no route yet. Do not run the prompt script on prod here; it is Nia's, at the live gate.
- [ ] `/review-step` then `/close-step` (no schema change).

## Docs to update

`FILE_MAP.md` regenerated.
