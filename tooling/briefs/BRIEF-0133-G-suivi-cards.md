<!-- slug: suivi-cards -->
# BRIEF 0133-G — "The requests outside the list, in « Suivi »"

Lot: LOT-0133-atelier-desk.md (authoritative on conflict)
Depends on: BRIEF-0133-D, BRIEF-0133-F
Patch: tooling/briefs/BRIEF-0133-G-suivi-cards.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `frontend/src/creation/Dashboard.svelte` -> `<div class="dashboard">` once.
- `tooling/standards/ARCHITECTURE_DECISIONS.md` -> its last record is TICKET-0132's.

## Facts carried

### R-18 — `dashboard_tab.py` DT2
Opened: its implementation.
Finding: `dashboard.svelte.js` holds no POST.
Consequence: The cards have their own store.

## Contracts

### C-04 — the journal, `journal_db.py`, `models/journal.py`, `writes/journal.py`
Produced by: B   Consumed by: C, D, G
`journal_path()`, `journal_exists()`, `ensure_journal()`, `open_journal()` (context manager), `get_journal` (FastAPI). Six tables (`desk-journal-schema.md`). Writers are commit-free; `sweep_interrupted(jdb)` at the sandbox's start.

### C-09 — the cards' routes
Produced by: G   Consumed by: G
`GET /api/desk/fiches` -> `{cards}`; `POST /api/desk/fiches/{id}/accepter|refuser` -> the card. Every environment; never creates a journal.

## Context

C1, R2: what the agent could not do is kept where Nia works, in prod as in the sandbox, and « Accepté » gives her the text that opens the ticket in the chat.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0133-G-suivi-cards.patch`.
   It holds:
   - `docs/launch-procedure.md` (edited)
   - `frontend/src/creation/Dashboard.svelte` (edited)
   - `frontend/src/creation/DeskCards.svelte` (new)
   - `frontend/src/creation/deskCards.svelte.js` (new)
   - `src/world_engine/cockpit/app.py` (edited)
   - `src/world_engine/cockpit/routes/desk_cards.py` (new)
   - `src/world_engine/desk_ticket.py` (new)
   - `tooling/standards/ARCHITECTURE_DECISIONS.md` (edited)
   - `tooling/verify/checks/desk_cards.py` (new)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`. `cd frontend`, `npm ci`, `npm run build`. `python tooling/glue/gen_decisions_index.py`.
3. Read the staged diff against this list; it must do this and no more:
   - `desk_ticket.py`: the text, no model. `cockpit/routes/desk_cards.py`: C-09.
   - `DeskCards.svelte` and its store, first in « Suivi »; nothing shows while there is no card.
   - The decision record, `docs/launch-procedure.md`.
   - Check `desk_cards.py`.
4. Prove the check by the mutations of « Done means », each reverted.

## Scope OUT

- The `regle_manquante` cards: 0134. Any other journal read in prod.
- `dashboard_metrics.py`, `dashboard_deferrals.py`.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-73: prod reads and answers cards, nothing else, and never creates the journal.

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

- [ ] PASS, under `tooling/verify/checks/`: `desk_cards.py`, `desk_agent.py`, `desk_apply.py`, `dashboard_tab.py`, `dashboard_registry.py`, `decisions_index.py`, `frontend_build_fresh.py`, `creation_island.py`,
      `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `desk_cards.py` (routes): drop the `journal_exists()` guard of `list_cards` -> DC1 red.
      - `desk_ticket.py`: drop the line of the known kinds -> DC3 red.
- [ ] `python tooling/verify/run.py --ticket TICKET-0133` -> every check PASS,
      `corpus_gate.py` included.
- [ ] Live: The ticket's « Live » list, items 1 to 8.
- [ ] `/review-step` then `/close-step` (no schema change).

## Docs to update

`ARCHITECTURE_DECISIONS.md`, `docs/launch-procedure.md` (in the patch); `DECISIONS_INDEX.md` and `FILE_MAP.md` regenerated.
