"""G1 check for TICKET-0133 (BRIEF-0133-F) -- the Atelier shows the desk: passages to comment, proposals under each comment, people without a fiche, and the closed list as served.

Static, plus the build.

DU1 -- `Atelier.svelte` mounts `<Desk day={desk} />` for the current day and a
   viewed one, publishes `satisfied(desk.corrected_text)`, and disables
   « Satisfaite » on `pending`, on `!desk` and while the desk is busy;
   `atelier.svelte.js` posts that `text`.
DU2 -- `desk.svelte.js` names every route of `routes/desk.py` it needs (each
   path's last word), holds no `fetch(` and no `$effect`, and its
   `MAX_COMMENT_CHARS` equals `writes/journal.py`'s.
DU3 -- the thread: `DeskComment.svelte` shows `proposals`, the question's
   options, three then all, « Tout accepter », « Relancer », « Envoyé dans
   Suivi »; `DeskProposal.svelte` the two buttons; `DeskPeople.svelte` « Créer
   sa fiche », « Rattacher », « Pas de fiche »; no component reads `payload`.
DU4 -- the note (N1): `Desk.svelte` lists `deskState.kinds`, and no label of
   `DESK_KINDS` is written in the Atelier's sources.
DU6 -- (TICKET-0134) the replay: `Atelier.svelte` mounts `<Replay {replay} />`
   once, on the current day, and `<Versions {replay} />` twice, and offers
   « Retirer cet effet » and « Remettre »; `Replay.svelte` says what is kept,
   lost and overwritten before its two buttons, one per mode, each disabled
   on its own refusal; `Versions.svelte` shows the carried corrections and
   the old versions, read-only; a built asset carries « Rejouer, mêmes dés ».
DU7 -- (TICKET-0137) a question that takes several answers: `DeskComment.svelte`
   mounts `<DeskMany {comment} />` on `question.multiple`; `DeskMany.svelte`
   ticks among all the options, filters them, and sends the ticked ids, its
   button disabled on none; a built asset carries « Rien de ce nom ».
DU5 -- a built asset carries « Tes commentaires » and « Personnes sans fiche ».

A missing file or an empty scan is a FAILURE.
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
ATELIER = ROOT / "frontend" / "src" / "atelier"
ASSETS = ROOT / "src" / "world_engine" / "cockpit" / "static" / "assets"
ROUTES = ROOT / "src" / "world_engine" / "cockpit" / "routes" / "desk.py"
sys.path.insert(0, str(ROOT / "src"))

FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


def _read(path: pathlib.Path) -> str:
    if not path.is_file():
        fail(f"{path.relative_to(ROOT)} is missing")
        return ""
    return path.read_text(encoding="utf-8")


def _holds(rule: str, name: str, *needles: str) -> None:
    text = _read(ATELIER / name)
    for needle in needles:
        if needle not in text:
            fail(f"{rule}: {name} lacks {needle!r}")


def main() -> None:
    page = _read(ATELIER / "Atelier.svelte")
    if page.count("<Desk day={desk} />") != 2:
        fail(f"DU1: Atelier.svelte mounts the desk {page.count('<Desk day={desk} />')} time(s)")
    button = re.search(r"disabled=\{([^}]*pending[^}]*)\}\s*onclick=\{\(\) => satisfied\(desk\.corrected_text\)\}", page)
    if button is None or "!desk" not in button.group(1) or "deskState.busy" not in button.group(1):
        fail("DU1: « Satisfaite » does not publish the corrected text, or its guards are incomplete")
    _holds("DU1", "atelier.svelte.js", "satisfied(text = null)", "'/publier', { text }")

    store = _read(ATELIER / "desk.svelte.js")
    paths = re.findall(r'@router\.(?:get|post)\("/api/desk/([^"]+)"\)', _read(ROUTES))
    paths += re.findall(r'@router\.(?:get|post)\("/api/desk/([^"]+)"\)', _read(ROUTES.with_name("desk_replay.py")))
    if len(paths) < 15:
        fail(f"DU2: {len(paths)} route(s) read")
    for path in paths:
        word = [p for p in path.split("/") if not p.startswith("{")][-1]
        if word not in store:
            fail(f"DU2: desk.svelte.js never calls {path}")
    if "fetch(" in store or "$effect" in store:
        fail("DU2: desk.svelte.js holds a fetch( or a $effect")
    from world_engine.desk_kinds import DESK_KINDS
    from world_engine.writes.journal import MAX_COMMENT_CHARS

    if f"MAX_COMMENT_CHARS = {MAX_COMMENT_CHARS};" not in store:
        fail("DU2: MAX_COMMENT_CHARS is out of step")

    _holds("DU3", "DeskComment.svelte", "comment.proposals", "comment.question.options", "SHOWN = 3",
           "Voir les autres choix", "Tout accepter", "Relancer", "Envoyé dans Suivi")
    _holds("DU3", "DeskProposal.svelte", "acceptProposal(proposal.id)", "refuseProposal(proposal.id)", "proposal.before",
           "proposal.after", "proposal.error")
    _holds("DU3", "DeskPeople.svelte", "Créer sa fiche", "Rattacher", "Pas de fiche")
    if page.count("<Replay {replay} />") != 1 or page.count("<Versions {replay} />") != 2:
        fail("DU6: Atelier.svelte does not mount the replay once and the versions twice")
    _holds("DU6", "Atelier.svelte", "Retirer cet effet", "Remettre", "withdrawEffect(effect.id)", "putBackEffect(effect.id)")
    _holds("DU6", "Replay.svelte", "replay.kept.corrections", "replay.kept.removals", "replay.lost.passages",
           "replay.lost.undecided", "sera perdu", "disabled={deskState.busy || replay.refusals.garder}", "replayDay('garder')",
           "disabled={deskState.busy || replay.refusals.refaire}", "replayDay('refaire')")
    _holds("DU6", "Versions.svelte", "replay.carried", "replay.versions", "editable={false}")
    _holds("DU7", "DeskComment.svelte", "{#if comment.question.multiple}<DeskMany {comment} />")
    _holds("DU7", "DeskMany.svelte", "comment.question.options.filter(", "ticked.includes(o.id) ||", "bind:group={ticked}",
           "ticked.length === 0", "answerMany(comment.id, ticked)")
    _holds("DU7", "desk.svelte.js", "{ option_ids: optionIds }")
    _holds("DU4", "Desk.svelte", "{#each deskState.kinds as kind", "kind.example", "Tes commentaires")
    sources = sorted(p for p in ATELIER.glob("*") if p.suffix in (".svelte", ".js"))
    if len(sources) < 7:
        fail(f"DU3: {len(sources)} Atelier source(s) read")
    for path in sources:
        text = path.read_text(encoding="utf-8")
        if ".payload" in text:
            fail(f"DU3: {path.name} reads a payload")
        for kind in DESK_KINDS:
            if f">{kind.label}<" in text or f"'{kind.label}'" in text:
                fail(f"DU4: {path.name} writes the kind « {kind.label} » by hand")
    built = [a.read_text(encoding="utf-8", errors="replace") for a in sorted(ASSETS.glob("*.js"))]
    if not any("Rejouer, mêmes dés" in t for t in built):
        fail("DU6: no built asset carries the replay (rebuild)")
    if not any("Rien de ce nom" in t for t in built):
        fail("DU7: no built asset carries the several answers (rebuild)")
    if not any("Tes commentaires" in t and "Personnes sans fiche" in t for t in built):
        fail("DU5: no built asset carries the desk (rebuild)")

    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: desk_ui -- DU1-DU7: the desk under the day, its thread, its people, its list and its replay, built")


if __name__ == "__main__":
    main()
