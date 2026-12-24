<!-- slug: decision-bench -->
# BRIEF 0133-A — "The closed list, the decision client and the bench"

Lot: LOT-0133-atelier-desk.md (authoritative on conflict)
Depends on: nothing in this lot
Patch: tooling/briefs/BRIEF-0133-A-decision-bench.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/ollama_client.py` -> `class _StreamThinkFilter:` once, `_connection_error(host, exc)`, no `system_one`.
- `tooling/verify/checks/llm_parse_chokepoint.py` -> `PERMANENT_ALLOW` names `ollama_client.py::chat_stream`.
- `src/world_engine/llm_parse.py` -> `extract_object` imports only `ollama_client.strip_think`.

## Facts carried

### R-05 — `llm_parse_chokepoint.py`
Opened: its implementation, `PERMANENT_ALLOW`.
Finding: `json.loads` is allowed only at named sites; the Ollama transports are named by function.
Consequence: `ollama_client.system_one` is added there.

### R-07 — Ollama decision models
Opened: docs.ollama.com/api/systemone.md, read 2026-12-18.
Finding: `POST /v1/systemone` `{model, state, questions}`; a `choice` question takes `criteria`, option -> description; the answer is `answers.<name>.{choice, probabilities, confidence}`; 400 too long or unsupported, 404 not pulled; Ollama 0.35.0, 0.35.1 for Clef. The guide says 2 to 26 options, the reference 2 to 255; 26 is kept. French is promised by no page.
Consequence: The transport is `system_one`; the bench measures French.

## Contracts

### C-01 — the closed list, `desk_kinds.py`
Produced by: A   Consumed by: B, C, D, F, G
`DESK_KINDS: tuple[DeskKind]` (`key, label, description, example, needs_germ`), keys in order `passage, fait_modifier, fait_ajouter, fait_retirer, renommer, relation, personnage_creer, personnage_rattacher`; `KIND_BY_KEY`; `OUT_OF_LIST = "hors_liste"`; `CONFIDENCE_FLOOR = 0.6`; `offered_kinds(has_germ)`. Stdlib only.

### C-02 — one decision, `decision_client.py`
Produced by: A   Consumed by: C
`decide(question, state, *, model, system_prompt, user_template, chat=None, post=None) -> Decision(choice, confidence, ranked, engine)`; `choice` is always an option's key, `ranked` every key, likeliest first. `engine_for(model)`: `systemone` for `nimble`, `tev1`, `clef-flash`, `clef`, else `chat` with a JSON schema (confidence 1.0 or 0.0). Raises `DecisionError`, `LlmParseError`, `OllamaError`.

### C-03 — the questions, `desk_questions.py`
Produced by: A   Consumed by: C
Builders return a `Question`, or a `Coded(question, values)` whose `resolve(key)` gives the `Candidate(value, label)` back; `NONE_KEY = "aucun"`; at most 25 candidates. The model never sees a `value`. `ASKED_FR`: the step as asked to the creator.

## Context

The desk decides with many small closed questions. This brief builds the list, the questions and the client, and lets Nia measure the candidate models in French on her own machine before anything else exists.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0133-A-decision-bench.patch`.
   It holds:
   - `scripts/bench_desk.py` (new)
   - `scripts/desk_prompts.py` (new)
   - `src/world_engine/decision_client.py` (new)
   - `src/world_engine/desk_kinds.py` (new)
   - `src/world_engine/desk_questions.py` (new)
   - `src/world_engine/ollama_client.py` (edited)
   - `tooling/bench/desk_comments_fr.json` (new)
   - `tooling/verify/checks/desk_decisions.py` (new)
   - `tooling/verify/checks/llm_parse_chokepoint.py` (edited)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - `desk_kinds.py`: C-01, the sentiments and strengths of a relation.
   - `decision_client.py`: C-02. `desk_questions.py`: C-03.
   - `ollama_client.system_one`: the transport of `/v1/systemone`, allow-listed in `llm_parse_chokepoint.py`.
   - `scripts/desk_prompts.py`: the five prompt texts, shared by the seed (C) and the bench.
   - `scripts/bench_desk.py` and `tooling/bench/desk_comments_fr.json`: 32 labelled comments; per model, accuracy by step, median time, and for each floor the share asked to Nia and the errors left.
   - Check `desk_decisions.py`.
4. Prove the check by the mutations of « Done means », each reverted.

## Scope OUT

- The agent, its prompts in the database: C.
- Choosing the model or the floor: Nia, from the bench.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-19: no prompt is resolved here; the bench runs outside the engine.
- INV-48: `desk_prompts.py` is the seed's source, as `seed_pilot.py`'s constants are.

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

- [ ] PASS, under `tooling/verify/checks/`: `desk_decisions.py`, `llm_parse_chokepoint.py`,
      `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `decision_client.py`: drop the `if choice not in keys` raise of `_chat` -> DD3 red.
      - `desk_questions.py`: drop `candidate.value in seen or` -> DD2 red.
- [ ] `corpus_gate.py` is red only on the ticket's checks a later brief
      creates, if at all.
- [ ] Live: `python scripts/bench_desk.py --limite 3` with Ollama running prints a table, or the `ollama pull` line of each absent model.
- [ ] `/review-step` then `/close-step` (no schema change).

## Docs to update

`FILE_MAP.md` regenerated.
