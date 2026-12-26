"""G1 check for TICKET-0135 (BRIEF-0135-C) -- « Mettre à jour le monde » is one click in prod's header, absent from the sandbox's.

Static, plus the build.

WU1 -- `Header.svelte` holds the button once, inside a block that asks
   `environmentState.loaded`, not `sandbox`, and an active world; it calls
   `updateWorld()` directly, with no confirmation before.
WU2 -- `worldSync.svelte.js` posts the very path of `routes/world_sync.py`
   through `api`, reads `ask`, `changed` and `message`, reloads the page after
   an update, and holds no `fetch(` nor `$effect`.
WU3 -- `WorldSync.svelte` shows the running, refused, asked and done states;
   « Mettre à jour quand même » sends `updateWorld(true)`, and nothing else
   does; `App.svelte` mounts it once.
WU4 -- a built asset carries « Mettre à jour le monde ».

A missing file or an empty scan is a FAILURE.
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
FRONT = ROOT / "frontend" / "src"
ROUTE = ROOT / "src" / "world_engine" / "cockpit" / "routes" / "world_sync.py"
ASSETS = ROOT / "src" / "world_engine" / "cockpit" / "static" / "assets"
FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


def _read(path: pathlib.Path) -> str:
    if not path.is_file():
        fail(f"{path.relative_to(ROOT)} is missing")
        return ""
    return path.read_text(encoding="utf-8")


def main() -> int:
    header, store = _read(FRONT / "Header.svelte"), _read(FRONT / "creation" / "worldSync.svelte.js")
    dialog, app = _read(FRONT / "creation" / "WorldSync.svelte"), _read(FRONT / "App.svelte")

    block = re.search(r"\{#if ([^}]*)\}\s*<button class=\"btn-icon world-sync\"(.*?)</button>\s*\{/if\}", header, re.S)
    if block is None or header.count("Mettre à jour le monde") != 1:
        fail("WU1: the header does not hold one guarded button")
    else:
        for needle in ("environmentState.loaded", "!environmentState.sandbox", "serverState.worldId"):
            if needle not in block[1]:
                fail(f"WU1: the button does not ask {needle}")
        if "onclick={() => updateWorld()}" not in block[2]:
            fail("WU1: the click does not update at once")

    path = re.search(r'@router\.post\("([^"]+)"\)', _read(ROUTE))
    if path is None or f"api('{path[1]}'" not in store:
        fail("WU2: the store does not post the route's path through api")
    for needle in ("even_if_moved: evenIfMoved", "answer.ask === true", "answer.changed === true", "answer.message",
                   "window.location.reload()"):
        if needle not in store:
            fail(f"WU2: the store lacks {needle!r}")
    for banned in ("fetch(", "$effect"):
        if banned in store:
            fail(f"WU2: the store holds {banned}")

    for needle in ("worldSync.busy", "worldSync.error", "worldSync.asks", "worldSync.message", "Annuler"):
        if needle not in dialog:
            fail(f"WU3: the dialog lacks {needle!r}")
    if not re.search(r"onclick=\{\(\) => updateWorld\(true\)\}>Mettre à jour quand même<", dialog):
        fail("WU3: « Mettre à jour quand même » does not say yes")
    if sum(p.read_text(encoding="utf-8").count("updateWorld(true)") for p in FRONT.rglob("*.svelte")) != 1:
        fail("WU3: something else says yes for her")
    if app.count("<WorldSync />") != 1:
        fail("WU3: App.svelte does not mount the dialog once")

    built = [p.read_text(encoding="utf-8") for p in ASSETS.glob("*.js")]
    if not any("Mettre à jour le monde" in text for text in built):
        fail("WU4: no built asset carries the button")

    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        return 1
    print("PASS: world_sync_ui -- WU1-WU4: one click in prod's header, one dialog, one yes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
