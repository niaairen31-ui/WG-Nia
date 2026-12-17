<!-- slug: atelier-page -->
# BRIEF 0132-D — "The Atelier page and the « BAC À SABLE » header"

Lot: LOT-0132-sandbox-atelier.md (authoritative on conflict)
Depends on: BRIEF-0132-C (C-06); A and B landed.

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/cockpit/routes/atelier.py` -> the three routes of C-06,
  from brief C; `tooling/verify/checks/atelier.py` -> AT1 to AT3.
- `frontend/src/lib/router.js:10` -> `export const SHELL_ROUTES =
  ["/play", "/creation", "/creation/{sub_tab}", "/observation", "/journee",
  "/lore"];`; l.22 the `/lore` branch of `parse`; l.35 `export function
  navigate(surface, subTab)`.
- `src/world_engine/cockpit/app.py:359` -> `_SHELL_ROUTES = ("/play",
  "/creation", "/creation/{sub_tab}", "/observation", "/journee",
  "/lore")`.
- `frontend/src/App.svelte:7, 29, 59` -> `import Lore`, the exclusion test
  `surface !== 'observation' && surface !== 'journee' && surface !==
  'lore'`, `<Lore active={currentSurface === 'lore'} />`.
- `frontend/src/Header.svelte` -> l.65 `onMount(() => { loadWorldPhase();
  });`, l.71 `<header>`, l.82 the Lore `mode-tab`, l.91 `<DayRunBanner
  />`, l.101 `<span class="local-badge">`, l.139 its style.
- `frontend/src/journee/Journee.svelte:51, 53, 78, 90` ->
  `MAX_DECLARATION_CHARS = 4000`, the `$effect` reading
  `serverState.worldId` / `playerId`, the `app-view` root with
  `style:display`, a `queue-panel`.
- `frontend/src/creation/sheetRequest.svelte.js:32` -> `export async
  function api(path, options)`.
- `frontend/src/creation/tabs.js:405` -> the `queue` sub-tab key.
- `tooling/standards/ARCHITECTURE_DECISIONS.md` -> the last record is
  « ## TICKET-0128 -- the player's day ... », followed by `---` and
  « *Co-built with Claude, June 2026.* ».

## Facts carried

### R-19 — shell surfaces
Finding: `SHELL_ROUTES` (router.js l.10) and `_SHELL_ROUTES` (app.py
l.359) are both `["/play", "/creation", "/creation/{sub_tab}",
"/observation", "/journee", "/lore"]`; `parse` maps `/lore` (l.22) and
falls back to `play`; `navigate(surface, subTab)` (l.35). App.svelte
imports each surface (Lore l.7), `applyRoute` calls `showSurface` unless
the surface is `observation`, `journee` or `lore` (l.29), mounts `<Lore
active={currentSurface === 'lore'} />` (l.59). Header: `mode-tab` buttons
(Lore l.82), `<DayRunBanner />` (l.91), `<span class="local-badge">`
(l.101), its style (l.139).
Consequence: `/atelier` last in both lists, the `parse` branch,
`'atelier'` in the exclusion test, the mount, the tab.

### R-20 — `legacy_mount.py` rule 7
Finding: `_SHELL_ROUTES` (AST) must equal router.js `SHELL_ROUTES`
(regex) as ORDERED lists.
Consequence: both lists change in this one commit, same order.

### R-21 — Journée as the surface pattern
Finding: `let { active = false } = $props();`; `MAX_DECLARATION_CHARS =
4000` mirrored by hand from `writes/pipeline.py:53` (l.51); a `$effect`
(l.53) reads `void serverState.worldId; void serverState.playerId;` then
reloads; the root is `<div class="app-view" id="journee-view"
style:display={active ? '' : 'none'}>` (l.78); panels use
`class="queue-panel"` (l.90).
Consequence: the Atelier mounts the same way.

### R-22 — requests and errors
Finding: `api(path, options)` throws `new Error(errorMessage(data, ...))`
on a non-OK answer and returns the JSON. INV-69: no file outside
`joueur/` and `lib/errorMessage.js` reads `detail` into a message.
Consequence: every request through `api`; errors shown are `e.message`.

### R-23 — poll and store shape
Finding: `DayRunBanner.svelte` polls every 5 s from `onMount` with
`setInterval` and clears it on destroy; `journee/dayRuns.svelte.js`
exports a `$state` object and async functions calling `api`.
Consequence: the Atelier's poll is an `onMount` interval, never a
`$effect` (INV-55).

### R-26 — the review queue
Finding: Création's sub-tab key `queue` (tabs.js l.405).
Consequence: « Ouvrir la file » is `navigate('creation', 'queue')`.

## Contracts

### C-06 — routes (consumed; produced by C)
- `GET /api/environment` -> `{"sandbox": bool}`.
- `GET /api/atelier` -> 403 outside the sandbox; else `{"character":
  {"id", "name"}, "days": [{batch_id, day_number, state, state_label}],
  "current": <day detail> | null}`.
- `GET /api/atelier/jour/{batch_id}` -> `<day detail>`; 404 « Journée
  introuvable. ».
- Day detail: `{batch_id, day_number, state, state_label,
  declared_action, passages: [str], effects: [{label, status,
  status_label, rationale, note}], pending, pending_creations, failure:
  null | {stage_label, code_label, reason}}`; `state` in `en_cours`,
  `a_lire`, `publiee`, `en_echec`, `abandonnee`.
- Actions: `POST /api/day/declare` `{declared_action}`; `POST
  /api/day-runs/{batch_id}/publier` `{"text": null}`; `POST
  /api/day-runs/{batch_id}/relancer`; `POST
  /api/day-runs/{batch_id}/abandonner`.

### C-07 — the environment store (produced here)
`frontend/src/lib/environment.svelte.js`: `export const environmentState
= $state({ sandbox: false, loaded: false })`; `export async function
loadEnvironment()` calls `api('/api/environment')`, sets `sandbox` and
`loaded`; a failure leaves `sandbox` false and `loaded` true.

### C-08 — the Atelier store (produced here)
`frontend/src/atelier/atelier.svelte.js`: `atelierState = $state({
character: null, days: [], current: null, viewed: null, draft: '',
busy: false, error: '' })`; `loadAtelier()` (GET `/api/atelier`, sets
`character`, `days`, `current`, clears `viewed` when it names the current
day); `viewDay(batchId)` (GET `/api/atelier/jour/{id}` into `viewed`; the
current day's id sets `viewed` null); `declare()` (POST declare with
`draft`, then `draft = ''` and `loadAtelier()`); `satisfied()` (POST
`publier` `{"text": null}` on `current.batch_id`, then `loadAtelier()`);
`relaunch()` / `abandon()` (the two routes on `current.batch_id`, then
`loadAtelier()`). Every call through `api`; `error` = `e.message`; `busy`
true during an action.

## Context

The sandbox applies a day's consequences (B) and the Atelier's data is
served (C). This brief draws the one page Nia asked for: the declaration,
the narrative and, later, her comments, together and light
(TICKET-0132, K1, L1, M1, P1). In the sandbox the header says « BAC À
SABLE » and shows the « Atelier » tab; in prod neither exists.

## Scope IN

1. New `frontend/src/lib/environment.svelte.js`: C-07 exactly, with a
   header comment naming TICKET-0132 (K1).
2. `frontend/src/Header.svelte`:
   - import `environmentState`, `loadEnvironment` from
     `./lib/environment.svelte.js`;
   - `onMount(() => { loadWorldPhase(); loadEnvironment(); });`;
   - `<header class:sandbox-header={environmentState.sandbox}>`;
   - after the Lore `mode-tab` (l.82): `{#if environmentState.sandbox}<button
     class="mode-tab" class:active={activeSurface === 'atelier'}
     onclick={() => switchSurface('atelier')}>Atelier</button>{/if}`;
   - before the `local-badge` span (l.101): `{#if
     environmentState.sandbox}<span class="sandbox-badge" title="Copie de la
     prod : les journées s'y appliquent sans revue">BAC À SABLE</span>{/if}`;
   - styles, in this component's `<style>`: `header.sandbox-header {
     border-bottom: 3px solid #c2410c; }` and `.sandbox-badge {
     background: #c2410c; color: #fff; font-weight: 700; font-size: 11px;
     border-radius: 4px; padding: 2px 8px; letter-spacing: 0.04em; }`.
3. Shell route, both sides in this commit (R-20): `router.js`
   `SHELL_ROUTES` gains `"/atelier"` last, and `parse` a branch
   `if (pathname === "/atelier") { return { surface: "atelier", subTab:
   null }; }` after the `/lore` one; `app.py` `_SHELL_ROUTES` gains
   `"/atelier"` last.
4. `frontend/src/App.svelte`: `import Atelier from
   './atelier/Atelier.svelte';` after the Lore import; the exclusion test
   gains `&& surface !== 'atelier'`; `<Atelier active={currentSurface ===
   'atelier'} />` after `<Lore ... />`.
5. New `frontend/src/atelier/atelier.svelte.js`: C-08 exactly.
   `MAX_DECLARATION_CHARS = 4000` exported here, with the comment that it
   mirrors `writes/pipeline.py`'s by hand (as Journée's does). No `$effect`
   in this file.
6. New `frontend/src/atelier/Atelier.svelte`, header comment naming
   TICKET-0132 (L1, M1, P1). `let { active = false } = $props();`. Root
   `<div class="app-view" id="atelier-view" style:display={active ? '' :
   'none'}>`. Load: a `$effect` reading `void serverState.worldId; void
   serverState.playerId;` and `environmentState.sandbox`, calling
   `loadAtelier()` only when `environmentState.sandbox` (R-21's shape).
   Poll: `onMount` starts `setInterval(..., 5000)` calling `loadAtelier()`
   only when `active && atelierState.current?.state === 'en_cours'`, and
   clears it on destroy. Content, by the lot's page table:
   - not in the sandbox: one `queue-panel` with « L'Atelier n'existe que
     dans le bac à sable. »;
   - else a title « Atelier — {character.name} », `atelierState.error`
     shown when set;
   - a row of day buttons, newest first, « Jour {day_number} » with its
     `state_label`, the current one marked (`class:atelier-day-current`),
     a click `viewDay(batch_id)`;
   - `viewed` set: its declaration, its passages as an `<ol
     class="atelier-passages">` (one `<li>` per passage, the number shown
     by the list), read only, and a button « Revenir à la journée en
     cours » (`viewDay(<current batch_id>)`, or `viewed = null` when there
     is no current day);
   - no current day: a `<textarea>` bound to `atelierState.draft`,
     `maxlength={MAX_DECLARATION_CHARS}`, placeholder « Que fait
     {character.name} aujourd'hui ? », and « Lancer la journée »
     (`declare()`), disabled while the draft is blank or `busy`;
   - current `en_cours`: « Jour {n} », the declaration, « Journée en
     calcul… »;
   - current `en_echec`: the declaration, « {stage_label} — {code_label} :
     {reason} » when `failure` is set, « Relancer » (`relaunch()`) and
     « Abandonner » (`abandon()`), both disabled while `busy`;
   - current `a_lire`: « Jour {n} », the declaration under a heading
     « Déclaration », the passages `<ol class="atelier-passages">` under
     « Récit », then `<details class="atelier-effects">` (no `open`
     attribute: folded, M1) whose `<summary>` reads « Ce qui a changé dans
     le monde ({effects.length}) » and whose list shows « {label} —
     {status_label} », the `rationale` and the `note` when set; when
     `pending > 0`: « {pending} proposition(s) attendent ta revue — dont
     {pending_creations} création(s) d'entité. » and « Ouvrir la file »
     (`navigate('creation', 'queue')`); last, « Satisfaite — journée
     suivante » (`satisfied()`), `disabled={atelierState.busy ||
     atelierState.current.pending > 0}`.
   - Styles in this component's `<style>`, class names prefixed
     `atelier-` only (stylesheet partition), readable line length for the
     passages (`max-width: 70ch`), the passage numbers visible.
7. Build: `cd frontend`, `npm run build`; commit the output under
   `src/world_engine/cockpit/static/`.
8. `tooling/verify/checks/atelier.py` gains AT4 -- static: `router.js`
   `SHELL_ROUTES` and `app.py` `_SHELL_ROUTES` both end with
   `"/atelier"`; `Header.svelte` holds « BAC À SABLE » and the `Atelier`
   `mode-tab`, each inside an `{#if environmentState.sandbox}` block;
   `App.svelte` mounts `<Atelier active=`; `atelier/Atelier.svelte` holds
   « Satisfaite », « Ce qui a changé dans le monde », « Journée en
   calcul… », « Ouvrir la file », a `<details class="atelier-effects"`
   without ` open`, and `disabled={` naming `pending`; no `fetch(` under
   `frontend/src/atelier/` nor in `lib/environment.svelte.js`; no
   `$effect` in `atelier/atelier.svelte.js`; a built asset under
   `cockpit/static/assets/` carries « BAC À SABLE » and « Satisfaite ».
   The docstring gains AT4.
9. `tooling/standards/ARCHITECTURE_DECISIONS.md`: a record inserted after
   the TICKET-0128 record, before the closing `---`, verbatim:
   ```
   ## TICKET-0132 -- the sandbox and the Atelier (BRIEF-0132-a, BRIEF-0132-b, BRIEF-0132-c, BRIEF-0132-d, no schema change)

   Nia tests days in series without reviewing them, in a copy of her
   world. E1 -- `WORLD_ENGINE_ENV=sandbox` binds the engine to its own
   file, `~/.world_engine/sandbox/world_engine_sandbox.db`, and never
   combines with `WORLD_ENGINE_DATABASE_URL`; `db.IS_SANDBOX` is true there
   only. `scripts/sandbox_copy.py` replaces that file with a copy of prod
   through SQLite's backup API, into a connection on the sandbox file,
   never a rename over it (a stale `-wal` would be replayed onto the new
   file); it asks « OUI » and refuses while a cockpit answers on 8002. The
   copy is the one path that overwrites a database wholesale; it never
   writes prod. Rejected: E2, copying one world inside the prod database
   (93 cascade tables to remap, ids inside JSON; reactivation: Nia wants
   the test world and the real one side by side in one cockpit).

   K1 -- the sandbox cockpit listens on 8002 beside prod on 8000 (8001 is
   `.claude/launch.json`'s), refuses to start before the first copy, and
   wears « BAC À SABLE » in its header. Rejected: K2, one at a time.

   F1, P1 -- in the sandbox only, the worker applies a resolved day's
   `proposed` rows through `_approve_apply_and_commit` with no review
   recorded (INV-15's shape; `mutation_review.via` stays `unit|batch`), a
   `sandbox-auto` line in `creator_notes`; `entity_creation` waits for
   Création and `quest_offer_creation` for the creator's flags (INV-63); a
   failed apply stays `approved` with its error, so publication waits, as
   C1 of TICKET-0128 says. An auto-apply failure is logged, never a day
   failure. Rejected: F2, a one-click « Tout approuver » in prod; P2,
   publishing past the waiting proposals.

   L1, M1, G1 -- the Atelier (`/atelier`, its tab shown only in the
   sandbox) reads the active PC's days: the declaration box, or the
   current day's declaration, its narrative cut into numbered passages
   (`atelier_reads.passages`, the cut TICKET-0133 will name), « Ce qui a
   changé dans le monde » folded, what still waits for the creator, and
   « Satisfaite », which publishes the narrator's text and opens the next
   declaration. Nia writes each declaration. Rejected: L2, a section of
   Journée; M2, the effects always shown.

   **INV-72.** Only the sandbox applies a day's proposals unreviewed.
   Held in `.claude/rules/day-chain.md`. Gate: `sandbox_apply.py`.
   « Creator control is structural » and INV-14 name it. PP3 of
   `proposal_producers.py` names `cockpit/day_sandbox.py` as the one
   non-producing module allowed to apply, while it starts with
   `require_sandbox()` (AMENDMENT-0132-01); INV-15 says « outside the
   sandbox ».

   Deferred to TICKET-0133: the comment desk, its closed list, the
   « Suivi » cards, the journal (J1). To TICKET-0134: the snapshots (H1),
   « Rejouer la journée », the « règle manquante » report (D1).
   ```
   Then regenerate `DECISIONS_INDEX.md` (`python
   tooling/glue/gen_decisions_index.py`).

## Scope OUT

- The comment thread, clicking a passage to comment on it, the desk: 0133.
- Rewriting the narrative in the Atelier before « Satisfaite » (Journée's
  « À publier » keeps it): 0133.
- The quest pin at the declaration in the Atelier: Journée keeps it.
- « Rejouer la journée », snapshots: 0134.
- The home page (`accueil.html`) and the player shell (`/jouer`): no
  sandbox mark there.
- The legacy document: untouched.
- Any backend change beyond `_SHELL_ROUTES`.

## Invariants to defend

- INV-69: every request through `api`; no `detail` read here.
- INV-55: no `$effect` in the store; the component's `$effect` assigns no
  `$state` it reads.
- INV-49/INV-50: the Atelier is a top-level surface like Journée, not a
  Création page; no `CREATION_TABS` or island entry.
- INV-72 (B): the page applies nothing; « Satisfaite » only publishes,
  through the existing route and its C1 refusal.

## Decision rights

STOP: an anchor does not hold; `legacy_mount.py`, `observation_surface.py`,
`shell_height_chain.py`, `stylesheet_partition.py`,
`static_asset_freshness.py`, `frontend_error_message.py`,
`effect_self_write.py`, `active_pc_selector.py`, `day_runs.py` (its DR7
reads `Header.svelte`) or `decisions_index.py` goes red and needs that
check changed; the header's height changes (the badge must fit in the
existing header row).
ADAPT: `Header.svelte`'s `onMount` is written differently from l.65 ->
add `loadEnvironment()` to it, report. A class name collides with an
existing selector (stylesheet_partition rule 2) -> rename with the
`atelier-` / `sandbox-` prefix, report.
REPORT-ONLY: the browser tab title.

> Any finding not listed above that touches neither a CLAUDE.md invariant nor a
> `danger_class` of this ticket: resolve it by the most conservative option
> available, proceed, and report it. Any finding that touches an invariant or a
> `danger_class` is a STOP, whether or not it is listed.

## Done means

- [ ] `python tooling/verify/checks/atelier.py` -> PASS (AT1 to AT4); AT4
      proven by named mutations, each then reverted: drop `"/atelier"` from
      `router.js` only (legacy_mount and AT4 both red); add ` open` to the
      `<details>`; move the Atelier tab out of its `{#if}`.
- [ ] `python tooling/verify/run.py --ticket TICKET-0132` -> every linked
      check PASS, `corpus_gate.py` included.
- [ ] The build output is committed and fresh.
- [ ] Live: the ticket's « Live » list, items 1 to 6.
- [ ] `/review-step` then `/close-step` (no schema change).

## Docs to update

- `ARCHITECTURE_DECISIONS.md` and the regenerated `DECISIONS_INDEX.md`
  (Scope IN 9).
- `.claude/rules/frontend.md`: no change (no new frontend invariant).
- `FILE_MAP.md`: regenerate if `gen_file_map.py` reports it stale (it maps
  Python modules only).
