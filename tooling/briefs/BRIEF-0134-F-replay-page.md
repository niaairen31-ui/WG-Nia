<!-- slug: replay-page -->
# BRIEF 0134-F — "The replay on the Atelier page, and the decision record"

Lot: LOT-0134-replay-day.md (authoritative on conflict)
Depends on: BRIEF-0134-E
Patch: tooling/briefs/BRIEF-0134-F-replay-page.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `frontend/src/atelier/Atelier.svelte` -> `<details class="atelier-effects">`; two `<Desk day={desk} />`.
- `frontend/src/atelier/desk.svelte.js` -> `act(path, body)`, `loadDesk(batchId)`.
- `tooling/standards/ARCHITECTURE_DECISIONS.md` -> its last entry is TICKET-0136.

## Facts carried

### R-12 — `atelier_reads.day_detail`
Opened: `atelier_reads.py`; `checks/atelier.py` AT2.
Finding: The outer keys are an exact set; an effect's keys are not.
Consequence: Each effect gains `id` and `removable`.

### R-13 — the pages
Opened: `frontend/src/atelier/*`; `checks/desk_ui.py`; `checks/atelier.py` AT4.
Finding: `desk.svelte.js` is the one store that calls `/api/desk/`; no `fetch(`, no `$effect` there.
Consequence: The replay's state and calls join it.

## Contracts

### C-06 — the ninth kind, `action_impossible`
Produced by: D   Consumed by: E, F
Payload `{position, reason}`; `before_text` the step's objective; accepting it returns None and changes nothing. A comment read so also writes one `regle_manquante` card. `comment_dict` gains `card_nature`.

### C-08 — the replay's routes
Produced by: E   Consumed by: F
`GET /api/desk/jour/{batch_id}/rejouer` -> `{generation, editable, waiting, carried, refusals: {garder, refaire}, kept: {corrections, removals}, lost: {passages, undecided}, withdrawn: [{mutation_id, label, detail, carried}], versions: [{generation, passages, comments}]}`; `POST` the same path `{mode}` -> `{ok, generation}`; `POST .../effets/{mutation_id}/retirer|remettre`. 403 outside the sandbox, 409 with its reason.

## Context

Everything answers; the page shows it. The panel says what is kept, lost and overwritten before the click.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0134-F-replay-page.patch`.
   It holds:
   - `frontend/src/atelier/Replay.svelte`, `Versions.svelte` (new)
   - `frontend/src/atelier/Atelier.svelte`, `DeskComment.svelte`, `desk.svelte.js`, `frontend/src/creation/DeskCards.svelte` (edited)
   - `tooling/standards/ARCHITECTURE_DECISIONS.md` (edited)
   - `tooling/verify/checks/desk_ui.py` (DU2, DU6)
2. Regenerate what the patch leaves out: in `frontend/`: `npm ci`, `npm run build`; `python tooling/glue/gen_decisions_index.py`; `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - « Rejouer la journée… » opens the panel: what is put back, what is lost, the warning, two buttons, each off with its reason when refused.
   - « Retirer cet effet » and « Remettre » in « Ce qui a changé dans le monde ».
   - The carried corrections, open when one did not pass; each old version folded, read-only.
   - A missing rule reads as such in the thread and in « Suivi ».
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- Any other change to the Atelier.
- Showing a published day's snapshots.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-20: no `payload` nor directive on the page.
- INV-55, INV-69: no `$effect` in the store, requests through `api`.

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

- [ ] PASS, under `tooling/verify/checks/`: `desk_ui.py`, `atelier.py`, `desk_cards.py`, `effect_self_write.py`, `frontend_error_message.py`, `module_budget.py`, `frontend_build_fresh.py`, `decisions_index.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `Atelier.svelte`: drop `<Replay {replay} />` -> DU6 red.
      - `Replay.svelte`: drop `replay.refusals.refaire` from the second button's `disabled` -> DU6 red.
      - `desk.svelte.js`: rename `'retirer'` -> DU2 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      red only on the ticket's checks a later brief creates, if at all.
- [ ] Live: The ticket's Live list.
- [ ] `/review-step` then `/close-step`.

## Docs to update

ARCHITECTURE_DECISIONS (in the patch) and its index; `FILE_MAP.md`; the frontend build.
