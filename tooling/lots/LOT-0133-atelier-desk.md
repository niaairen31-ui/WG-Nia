# LOT — TICKET-0133 "The Atelier's desk"

Lot RECON run in the chat session on `main` at `994b3b9` (PR #161,
TICKET-0132 merged; schema v2.34). Briefs are executed one per session; this
header is authoritative on any conflict with a brief's embedded copy.

## Objective and cut

Under a day in the Atelier, Nia writes a comment, on a passage or on the
whole day. The desk reads it as a chain of closed choices made by a small
model, asks her on a doubt, has a larger model write the words, and shows one
or two proposals under the comment. ✓ applies one through the creator's own
paths, in the sandbox only; a rewritten passage replaces the old one on the
page and is what « Satisfaite » publishes. A request outside the closed list
becomes a card in « Suivi », read and answered from the sandbox and from prod.
Everything the desk writes before a ✓ is in a journal file of its own.

The lot stops there. Not in it: undoing a day's effects, « Rejouer », the
« règle manquante » report (0134); carrying corrections to prod (0135).

## How this lot is built

The seven steps were written, run and proven in the chat session on a clone
of `main` at `994b3b9`. Each brief therefore comes with a patch of the same
name, `tooling/briefs/BRIEF-0133-<X>-<slug>.patch`: the commit itself, less
what is generated (`FILE_MAP.md`, `DECISIONS_INDEX.md`, the frontend build).
The executor applies it, regenerates, runs the checks, proves them by the
named mutations, reviews the diff against the brief and commits. Nothing is
retyped. The patches were applied in order on a CRLF checkout; after each,
the checks named in its brief were green, and the whole corpus after the last
(218 of 218, the seven new ones included). What no session without Ollama can
prove is the quality of a model's answers: that is the live gate.

## Briefs in this lot

- A -- `decision-bench`: the closed list, the questions, the decision client
  (`/v1/systemone` or a JSON schema), the bench and its 32 comments.
- B -- `desk-journal`: the journal file, its six tables, its writers; INV-73.
- C -- `desk-agent`: the agent, its words, its five prompts.
- D -- `desk-accept`: « Accepter », the desk's routes; INV-74.
- E -- `narrator-appearance`: outfits and looks told to the day's narrator.
- F -- `atelier-desk`: the desk on the Atelier page.
- G -- `suivi-cards`: the cards in « Suivi », the text to paste, the decision
  record.

## Dependency graph

A -> B -> C -> D -> F -> G, strictly (each imports the one before; G's patch
also edits `app.py` after D). E depends on nothing in this lot, but its patch
is cut after D: keep the order A to G. After A, Nia can run the bench from the
branch; nothing waits for its results.

## RECON

### R-01 — `db.py` listeners
Opened: `src/world_engine/db.py:103-160`.
Finding: `_enable_sqlite_foreign_keys` listens to `connect` on the `Engine` CLASS: foreign keys, WAL and `isolation_level = None` reach every engine. `_begin_sqlite_transaction` listens to `begin` on the world's `engine` ONLY.
Consequence: A second engine commits each statement alone unless it attaches its own `begin` listener (measured: without it a rollback keeps the row).

### R-02 — model metadata
Opened: `src/world_engine/models/__init__.py:20-66`; `schema_reconcile.py:31-35`; `db.py:163-170`.
Finding: The boot guard, `create_all` and `world_cascade.py` read `SQLModel.metadata`.
Consequence: Journal tables sit on their own `MetaData` and registry and are never imported by `models/__init__.py`.

### R-03 — `single_canon_write.py`
Opened: its implementation, `build_model_tables`, `check_file`.
Finding: Class-to-table attribution globs `models/*.py`, imported or not; a Session write it cannot attribute is a failure; tables outside `[CANON_TABLES]` are ignored.
Consequence: The journal models live in `models/journal.py`; no policy line is needed.

### R-04 — `json_ui_boundary.py` volet c
Opened: its implementation, `_scan_json_columns_one`.
Finding: The class regex is `class (\w+)\(SQLModel`; any JSON column of `models/*.py` must be allow-listed.
Consequence: The regex also accepts `JournalBase`; `DeskProposal.payload` is allow-listed with its reason.

### R-05 — `llm_parse_chokepoint.py`
Opened: its implementation, `PERMANENT_ALLOW`.
Finding: `json.loads` is allowed only at named sites; the Ollama transports are named by function.
Consequence: `ollama_client.system_one` is added there.

### R-06 — prompts
Opened: `prompt_registry.py:40-70`; `prompt_load.py`; `prompt_call.py`; `checks/prompt_registry.py`; `checks/world_premise.py` WP1, WP3.
Finding: Registry keys equal the usages seeded in `seed_pilot.py` (regex on `usage="..."`); each call site is `path:function`; every usage is in one of three literal premise tuples (14/17/18 before this lot). `prompt_load.load` gives the effective model, default `AUTHOR_MODEL`. `call_json` takes the caller's `chat`.
Consequence: Five usages: `desk_fact` creator, `desk_passage` player, `desk_decision`, `desk_name`, `desk_card` none (15/18/21).

### R-07 — Ollama decision models
Opened: docs.ollama.com/api/systemone.md, read 2026-12-18.
Finding: `POST /v1/systemone` `{model, state, questions}`; a `choice` question takes `criteria`, option -> description; the answer is `answers.<name>.{choice, probabilities, confidence}`; 400 too long or unsupported, 404 not pulled; Ollama 0.35.0, 0.35.1 for Clef. The guide says 2 to 26 options, the reference 2 to 255; 26 is kept. French is promised by no page.
Consequence: The transport is `system_one`; the bench measures French.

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

### R-12 — the passages
Opened: `atelier_reads.py:72-79`; `day_narration.py:124-147`.
Finding: A passage is a blank-line-separated block, its band marker first.
Consequence: A rewrite must stay one block and get its marker back from code, or the numbers shift.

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

### R-17 — `atelier.py` AT2 to AT4
Opened: its implementation.
Finding: `day_detail`'s keys and `/api/atelier`'s are exact sets; AT4 reads `Atelier.svelte` for « Ouvrir la file », « Satisfaite », a `disabled={` naming `pending`; no `fetch(` under `atelier/`.
Consequence: The desk has its own routes; `atelier_reads.py` and `routes/atelier.py` are untouched.

### R-18 — `dashboard_tab.py` DT2
Opened: its implementation.
Finding: `dashboard.svelte.js` holds no POST.
Consequence: The cards have their own store.

### R-19 — the rule files
Opened: `claude_md_contract.py:60-240`.
Finding: Ids run on without a gap (highest INV-72); every `paths:` glob matches a file; an enforcing check exists; budgets 22 000 and 4 000 characters.
Consequence: INV-73 in B, INV-74 in D; `desk.md`'s paths grow with the files.

### R-20 — names not taken
Opened: grep over `src`, `frontend/src`, `scripts`, `tooling/verify`.
Finding: No `desk_`, `/api/desk`, `journal.db`, `decision_client` before this lot.
Consequence: Every name is free.

## Contract sheet

Family rule: every kind is one entry in each of four places -- C-01's list,
`PROPOSAL_KINDS` and its CHECK (C-04), one step of the agent giving one payload
of C-06, one `APPLIERS` entry (C-07). DJ5, DA1 and DP1 fail when one is missing.

### C-01 — the closed list, `desk_kinds.py`
Produced by: A   Consumed by: B, C, D, F, G
`DESK_KINDS: tuple[DeskKind]` (`key, label, description, example, needs_germ`), keys in order `passage, fait_modifier, fait_ajouter, fait_retirer, renommer, relation, personnage_creer, personnage_rattacher`; `KIND_BY_KEY`; `OUT_OF_LIST = "hors_liste"`; `CONFIDENCE_FLOOR = 0.6`; `offered_kinds(has_germ)`. Stdlib only.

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

### C-07 — « Accepter », `cockpit/desk_apply.py`
Produced by: D   Consumed by: D, 0134, 0135
`accept(db, jdb, proposal, world_id)`, `refuse(jdb, proposal)`; `DeskRefused` leaves the proposal `proposed` with its reason.

### C-08 — the desk's routes, `/api/desk/...`
Produced by: D   Consumed by: F
`GET sortes` -> `{kinds: [{key, label, example}]}`; `GET jour/{batch_id}` -> `{batch_id, editable, passages: [{number, text, original}], corrected_text, comments, undecided, germs}`; `POST commentaires`, `commentaires/{id}/repondre|relancer|tout-accepter`, `propositions/{id}/accepter|refuser`, `jour/{batch_id}/personnes/{mutation_id}/creer|rattacher|ecarter`. 403 outside the sandbox, 409 on a day not `a_lire`.

### C-09 — the cards' routes
Produced by: G   Consumed by: G
`GET /api/desk/fiches` -> `{cards}`; `POST /api/desk/fiches/{id}/accepter|refuser` -> the card. Every environment; never creates a journal.

### C-10 — appearances
Produced by: E   Consumed by: —
`with_appearances(db, fact_sheet, character_id) -> FactSheet`; `FactSheet.appearances: tuple[tuple[str, str], ...] = ()`.

## Gate output

(a) Property trace -- by finding: second engine's transactions R-01 `db.py`;
metadata readers R-02 `schema_reconcile.py`, `db.py`; write attribution R-03,
JSON columns R-04, `json.loads` R-05, guarded applies R-10, Atelier keys R-17,
the dashboard store R-18, rule files R-19, each in the check's implementation;
prompt wiring R-06 `prompt_registry.py`, `prompt_load.py`; the endpoint R-07
Ollama's reference; write paths R-08 `crud/*.py`; germs R-09
`routes/creator.py`, `routes/mutations.py`; publication R-11
`writes/day_runs.py`; passages R-12 `atelier_reads.py`; fact sheet R-13
`day_resolve.py`; judge R-14 `day_narration_guard.py`; knowledge R-16
`facet_reads.py`.

(b) Case tables.

| The comment is read as | Steps | Gives |
|---|---|---|
| `hors_liste` | — | one card, no proposal |
| `passage` | `passage`, when the whole day is commented | the rewrite |
| `fait_modifier` | `fiche`, `fait` (`facette` first above 25 facts; none -> as an addition) | the fact |
| `fait_ajouter` | `fiche` (or the world), `facette`; a `bloc` already written -> a change | the fact |
| `fait_retirer` | `fiche`, `fait`; none -> `failed` | the removal |
| `renommer` | `fiche` | the name, found in the comment, not taken |
| `relation` | `qui`, `envers`, `sentiment`, `force` | the relation |
| `personnage_creer` | `personne`, when the day has unnamed people | the fiche |
| `personnage_rattacher` | `personne`, `fiche`; offered only with such people | the tie |
| any but the first two, on a passage | `recit` | a rewrite on « oui » or a doubt |

| Model's confidence | Step | Outcome |
|---|---|---|
| at or over the floor | any | decided, kept |
| under | any but `recit` | asked to the creator, the run stops, then resumes from the kept steps |
| under | `recit` | the rewrite is proposed |

| Proposal | Click | Outcome |
|---|---|---|
| `proposed` | ✓, applied | `accepted` |
| `proposed` | ✓, refused by the write path or stale | `proposed`, with its reason |
| `proposed` | ✗ | `refused` |
| `applying`, server restarted | — | `proposed`, « vérifie la fiche » |
| `accepted`, `refused` | any | 409 |

(c) Enumerations. Baseline corpus on `main`, 211 checks: one crash,
`day_mutations.py`, only when `WORLD_ENGINE_ENV` is unset (the chat's shell;
green with it set). After the lot: « PASS: corpus_gate — 218 check(s)
discovered, 218 executed, 218 passed ». `git ls-remote --heads origin`: no
`ticket/0133`.

(d) Done: the kinds' family is held by DJ5, DA1 and DP1.

(e) Gates satisfied, by running them: each brief's « Done means » names the
checks run on its commit.

## Amendments
