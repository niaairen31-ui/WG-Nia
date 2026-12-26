<!-- slug: update-button -->
# BRIEF 0135-C — "« Mettre à jour le monde », one click in prod's header"

Lot: LOT-0135-world-sync.md (authoritative on conflict)
Depends on: BRIEF-0135-A, BRIEF-0135-B
Patch: tooling/briefs/BRIEF-0135-C-update-button.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/cockpit/routes/world_sync.py` -> `POST /api/monde/mettre-a-jour`.
- `frontend/src/Header.svelte` -> `environmentState`, the « + Monde » button.
- `frontend/src/App.svelte` -> `<WorldCrud />`.
- `tooling/standards/ARCHITECTURE_DECISIONS.md` -> its last entry is TICKET-0134.

## Facts carried

### R-10 — the header and its dialogs
Opened: `frontend/src/Header.svelte`; `App.svelte`; `creation/Modal.svelte`, `worldCrud.svelte.js`, `sheetRequest.svelte.js`; `lib/environment.svelte.js`.
Finding: `environmentState` has `loaded` and `sandbox`; `api` throws the error's text alone; a deleted world does not refresh Play's frame. At 1600 px the header already wraps.
Consequence: The question is a 200 answer, not an error. After an update the page is reloaded. `.sub` is hidden under 1800 px, or the button would cut the title.

### R-11 — the documents under contract
Opened: `checks/claude_md_contract.py` (its constants); `.claude/rules/*.md`.
Finding: CLAUDE.md holds under 22 000 characters (21 177 before the lot); a rule file is listed there and each of its globs matches a file; the highest invariant is INV-75.
Consequence: INV-76, in a new `world-sync.md` whose `paths:` grow with the briefs.

## Contracts

### C-04 — the route
Produced by: A   Consumed by: C
`POST /api/monde/mettre-a-jour` `{even_if_moved: bool = false}`, on the active world -> `{ok: true, changed, message}`; `{ok: false, ask: true, message}` when she must say yes; 409 with its reason when refused.

## Context

The engine answers; this is the click. The dialog opens with the work already started: it reports, or asks once.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0135-C-update-button.patch`.
   It holds:
   - `frontend/src/creation/WorldSync.svelte`, `worldSync.svelte.js` (new)
   - `frontend/src/Header.svelte`, `App.svelte` (edited)
   - `tooling/verify/checks/world_sync_ui.py` (new, WU1-WU4)
   - `tooling/standards/ARCHITECTURE_DECISIONS.md`, `.claude/rules/world-sync.md` (edited)
2. Regenerate what the patch leaves out: in `frontend/`: `npm ci`, `npm run build`; `python tooling/glue/gen_decisions_index.py`; `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - The button shows in prod only, once the environment is known and a world is active.
   - The click updates at once; the dialog shows « est à jour », the refusal's reason, or the question with « Mettre à jour quand même » and « Annuler ».
   - Closing it after an update reloads the page.
   - The header's grey subtitle is hidden under 1800 px.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- A list of what was taken: Nia will not read it.
- A button in the sandbox: it never writes prod.
- Any other change to the header.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-69: the error's text comes through `api`.
- INV-55: no `$effect` in the store.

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

Never run `scripts/world_sync_undo.py`, `scripts/sandbox_copy.py` or the new
route on Nia's files: the check has its own.

## Done means

- [ ] PASS, under `tooling/verify/checks/`: `world_sync_ui.py`, `atelier.py`, `frontend_error_message.py`, `effect_self_write.py`, `module_budget.py`, `frontend_build_fresh.py`, `decisions_index.py`, `claude_md_contract.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `Header.svelte`: drop `!environmentState.sandbox` from the block -> WU1 red.
      - `worldSync.svelte.js`: drop the `worldSync.asks = answer.ask === true;` line -> WU2 red.
      - `App.svelte`: drop `<WorldSync />` -> WU3 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      green.
- [ ] Live: the ticket's Live list.
- [ ] `/review-step` then `/close-step`.

## Docs to update

ARCHITECTURE_DECISIONS (in the patch) and its index; `FILE_MAP.md`; the frontend build.
