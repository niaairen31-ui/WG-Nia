# BRIEF 0136-A -- "player-shell-scroll"

Lot: LOT-0136-player-shell-scroll.md (authoritative on conflict)
Depends on: nothing in this lot

## Anchors to confirm (Mini-RECON)

- `frontend/public/shared.css:11` -> `html, body { height: 100%; overflow: hidden; }`
- `frontend/src/joueur/JoueurApp.svelte` -> its `<style>` opens on `.joueur {`
- `tooling/verify/checks/player_shell.py` -> `main` runs `rule_psh1` to `rule_psh6`

## Facts carried

### R-01 -- the clipping rule
Opened: `frontend/public/shared.css:11, 30-38, 41`
Finding: `html, body { height: 100%; overflow: hidden; }`; `body` is
`display: flex; flex-direction: column`; `.app-view` is the cockpit's own
clipped column, its panels scroll inside it.
Consequence: a page that links `shared.css` needs a scrolling element of its
own; `shared.css` is not edited.

### R-02 -- the player page
Opened: `frontend/jouer.html`; `frontend/src/joueur/main.js`;
`frontend/src/joueur/JoueurApp.svelte:33-37`;
`grep -rnE "overflow|100vh" frontend/src/joueur` (empty)
Finding: `jouer.html` links `/static/shared.css` and holds
`<div id="app">`, a direct child of `body`; `JoueurApp` mounts in it; its
`<style>` holds `.joueur` and `.joueur-head` only. Nothing under `joueur/`
scrolls.
Consequence: `#app` becomes the scrolling flex child.

### R-03 -- the player bundle's stylesheet
Opened: `frontend/vite.config.js:12-23`; the built `static/jouer.html`
Finding: `jouer.html` is its own input; its component styles are built into
`assets/jouer-<hash>.css`, linked by `jouer.html` alone.
Consequence: a `:global(#app)` rule there never reaches the cockpit.

### R-04 -- the check
Opened: `tooling/verify/checks/player_shell.py` (rules PSH1 to PSH6, `main`)
Finding: rules run from one tuple in `main`; `_read` fails on a missing
file. None reads a style.
Consequence: PSH7 joins the tuple.

## Contracts

None.

## Context

Nia cannot create a character at `/jouer`: the page does not scroll. The
cause is one inherited rule (R-01). This runs before TICKET-0134.

## Scope IN

1. `git apply --index --3way tooling/briefs/BRIEF-0136-A-player-shell-scroll.patch`. It
   holds: the `:global(#app)` rule in `JoueurApp.svelte`; PSH7 and its
   docstring in `player_shell.py`; the decision entry in
   `tooling/standards/ARCHITECTURE_DECISIONS.md`.
2. In `frontend/`: `npm ci`, then `npm run build`; commit
   `src/world_engine/cockpit/static/` with the sources, the two old
   `assets/jouer-*` files removed.
3. `python tooling/glue/gen_decisions_index.py`; commit the index.
4. Commit the ticket, the lot, this brief and its patch with the step.

## Scope OUT

- `frontend/public/shared.css` and any cockpit file.
- The English skill names, the numbered laws (ticket, Carried forward).
- TICKET-0134 and TICKET-0135.

## Invariants to defend

INV-66: the player shell still imports nothing outside its folder and calls
only `/api/joueur/*` (PSH2, PSH3 stay green).

## Decision rights

STOP: an anchor does not hold; the build fails.
ADAPT: the patch does not apply only because of the decisions file's last
lines: place the entry above the footer's `---`, report.
REPORT-ONLY: another page that links `shared.css` and cannot scroll.

> Any finding not listed above that touches neither a CLAUDE.md invariant nor a
> `danger_class` of this ticket: resolve it by the most conservative option
> available, proceed, and report it. Any finding that touches an invariant or a
> `danger_class` is a STOP, whether or not it is listed.

## Done means

- [ ] `python tooling/verify/checks/player_shell.py` PASS, PSH7 included.
- [ ] Named mutations, each red then reverted: remove `overflow-y: auto;`
      from `JoueurApp.svelte` -> PSH7; remove it from the built
      `assets/jouer-*.css` -> PSH7.
- [ ] `python tooling/verify/checks/decisions_index.py` PASS.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` PASS.
- [ ] Live: `/jouer` scrolls to « Soumettre mon personnage ».
- [ ] `/review-step` then `/close-step`.

## Docs to update

ARCHITECTURE_DECISIONS (in the patch) and its index. No schema, CLAUDE.md or rules change.
