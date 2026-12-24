# LOT -- TICKET-0136 "player-shell-scroll"

## Objective and cut

The player shell's root scrolls. One rule in one component, one check rule,
the rebuild. No route, no schema, no cockpit file.

## Briefs in this lot

- A -- `player-shell-scroll`: the rule, PSH7, the build. Its patch,
  `BRIEF-0136-A-player-shell-scroll.patch`, was built and run in the chat.

## Dependency graph

One brief. Runs before TICKET-0134 because it blocks Nia, not by a
dependency.

## RECON

Measured on `main` after TICKET-0133 (tarball of 2026-12-23).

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

## Contract sheet

None: no interface crosses a brief.

## Gate output

(a) Property trace: `html, body` clipped -- R-01, `shared.css`; nothing
scrolls under `joueur/` -- R-02, the grep; own stylesheet -- R-03,
`vite.config.js`; PSH rules -- R-04, `player_shell.py`.
(b) Case table: page shorter than the window -> no scrollbar; longer ->
`#app` scrolls (measured in Chrome, 934 x 900).
(c) Enumeration: `grep -rnE "overflow|100vh" frontend/src/joueur` -> empty.
(d) No family contract.
(e) `player_shell.py` PSH7: satisfied by `JoueurApp.svelte` and the build;
`frontend_build_fresh.py`: satisfied by the rebuild. No file moves.

## Amendments
