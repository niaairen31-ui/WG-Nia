<!-- slug: atelier-desk -->
# BRIEF 0133-F — "The desk on the Atelier page"

Lot: LOT-0133-atelier-desk.md (authoritative on conflict)
Depends on: BRIEF-0133-D (C-08)
Patch: tooling/briefs/BRIEF-0133-F-atelier-desk.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `frontend/src/atelier/Atelier.svelte` -> two `<ol class="atelier-passages">`, one `onclick={() => satisfied()}`.
- `frontend/src/atelier/atelier.svelte.js` -> `export async function satisfied()`.
- `frontend/public/shared.css` -> `.btn-ghost`, `.btn-approve`, `.btn-reject`, `.btn-send`.

## Facts carried

### R-11 — publication
Opened: `writes/day_runs.py:59-74`; `cockpit/routes/day_runs.py:89-111`.
Finding: `publier` takes a `text`; `batch.final_result` is never touched; refused while a proposal of the day is `proposed` or `approved`.
Consequence: The corrected text is posted there; nothing new writes `pass_play`.

### R-17 — `atelier.py` AT2 to AT4
Opened: its implementation.
Finding: `day_detail`'s keys and `/api/atelier`'s are exact sets; AT4 reads `Atelier.svelte` for « Ouvrir la file », « Satisfaite », a `disabled={` naming `pending`; no `fetch(` under `atelier/`.
Consequence: The desk has its own routes; `atelier_reads.py` and `routes/atelier.py` are untouched.

## Contracts

### C-08 — the desk's routes, `/api/desk/...`
Produced by: D   Consumed by: F
`GET sortes` -> `{kinds: [{key, label, example}]}`; `GET jour/{batch_id}` -> `{batch_id, editable, passages: [{number, text, original}], corrected_text, comments, undecided, germs}`; `POST commentaires`, `commentaires/{id}/repondre|relancer|tout-accepter`, `propositions/{id}/accepter|refuser`, `jour/{batch_id}/personnes/{mutation_id}/creer|rattacher|ecarter`. 403 outside the sandbox, 409 on a day not `a_lire`.

## Context

The page agreed with Nia on 2026-12-17: the narrative, then her comments, the proposals under each comment, and, asked today, a note with the list of what the agent can correct.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0133-F-atelier-desk.patch`.
   It holds:
   - `frontend/src/atelier/Atelier.svelte` (edited)
   - `frontend/src/atelier/Desk.svelte` (new)
   - `frontend/src/atelier/DeskComment.svelte` (new)
   - `frontend/src/atelier/DeskPeople.svelte` (new)
   - `frontend/src/atelier/DeskProposal.svelte` (new)
   - `frontend/src/atelier/atelier.svelte.js` (edited)
   - `frontend/src/atelier/desk.svelte.js` (new)
   - `tooling/verify/checks/desk_ui.py` (new)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`. `cd frontend`, `npm ci`, `npm run build`.
3. Read the staged diff against this list; it must do this and no more:
   - `desk.svelte.js`: the store. `Desk.svelte`: the passages as buttons, the thread, the box, the note.
   - `DeskComment.svelte`, `DeskProposal.svelte`, `DeskPeople.svelte`.
   - `Atelier.svelte`: the desk replaces the plain passages; « Satisfaite » publishes `corrected_text`.
   - Check `desk_ui.py`.
4. Prove the check by the mutations of « Done means », each reverted.

## Scope OUT

- « Suivi »: G.
- Journée, the player shell, the legacy document.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-69: requests through `api`.
- INV-55: no `$effect` in the store; the component's effect assigns nothing it reads.
- INV-20: no `payload` reaches the page.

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

- [ ] PASS, under `tooling/verify/checks/`: `desk_ui.py`, `atelier.py`, `effect_self_write.py`, `frontend_error_message.py`, `frontend_build_fresh.py`, `stylesheet_partition.py`,
      `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `Atelier.svelte`: `satisfied()` -> DU1 red.
      - `desk.svelte.js`: rename the `ecarter` verb -> DU2 red.
- [ ] `corpus_gate.py` is red only on the ticket's checks a later brief
      creates, if at all.
- [ ] Live: The ticket's items 2, 4, 5 and 6 need the prompts delivered: at the end.
- [ ] `/review-step` then `/close-step` (no schema change).

## Docs to update

None.
