"""G1 check for TICKET-0133 (BRIEF-0133-G) -- a request outside the desk's list is a card in « Suivi », in the sandbox and in prod, and « Accepté » gives a text to paste (C1, R2).

DC1 -- with no journal, `GET /api/desk/fiches` is empty and makes no file.
DC2 -- outside the sandbox (`IS_SANDBOX` False): two cards are listed, the
   open ones first; « accepter » gives `ticket_text` and `acceptee`,
   « refuser » gives none; a second answer is a 409, an unknown card a 404.
DC3 -- the text holds the request, the world, the day, the passage, the three
   texts of the card and every kind's label; both natures have a title.
DC4 -- the page: `Dashboard.svelte` mounts `<DeskCards />` first;
   `DeskCards.svelte` shows the request, what was understood, the reason, the
   imagined kind, « Accepté », « Refusé », « Copier pour Claude »;
   `dashboard.svelte.js` is untouched by it (no `desk/`); a built asset
   carries « Demandes du guichet ».

Fresh temp databases; no Ollama.
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import desk_agent as da  # noqa: E402 -- its paths

CREATION = da.ROOT / "frontend" / "src" / "creation"
ASSETS = da.PKG / "cockpit" / "static" / "assets"
FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


def _cards(jdb, count: int) -> list:
    from world_engine.writes.journal import write_card, write_comment

    made = []
    for n in range(count):
        row = write_comment(jdb, world_ref="w", world_name="Aestia", character_ref="c", character_name="Ana",
                            batch_ref="b", day_number=4, body=f"demande {n}", passage_number=1, passage_text="Le passage.")
        made.append(write_card(jdb, comment=row, nature="nouvelle_sorte", understood="Compris.", reason="Raison.",
                               imagined_kind="Annuler un effet"))
    jdb.commit()
    return made


def rule_dc1(client) -> None:
    from world_engine import journal_db

    answer = client.get("/api/desk/fiches")
    if answer.status_code != 200 or answer.json() != {"cards": []} or journal_db.journal_path().exists():
        fail(f"DC1: no journal -> {answer.status_code} {answer.text[:100]}")


def rule_dc2(client) -> None:
    from world_engine.journal_db import ensure_journal, open_journal

    ensure_journal()
    with open_journal() as jdb:
        first, second = (c.id for c in _cards(jdb, 2))
    yes = client.post(f"/api/desk/fiches/{second}/accepter").json()
    listed = client.get("/api/desk/fiches").json()["cards"]
    if yes.get("status") != "acceptee" or not yes.get("ticket_text") or [c["id"] for c in listed] != [first, second]:
        fail(f"DC2: accepted {yes}, listed {[(c['id'], c['status']) for c in listed]}")
    no = client.post(f"/api/desk/fiches/{first}/refuser").json()
    if no.get("status") != "refusee" or no.get("ticket_text") is not None:
        fail(f"DC2: refused -> {no}")
    if client.post(f"/api/desk/fiches/{first}/accepter").status_code != 409 or \
            client.post("/api/desk/fiches/nobody/refuser").status_code != 404:
        fail("DC2: an answered or unknown card takes an answer")


def rule_dc3() -> None:
    from world_engine.desk_kinds import DESK_KINDS
    from world_engine.desk_ticket import FRAMES, TITLES, ticket_text
    from world_engine.journal_db import open_journal
    from world_engine.models.journal import CARD_NATURES

    if set(TITLES) != set(CARD_NATURES):
        fail(f"DC3: the titles are {sorted(TITLES)}")
    with open_journal() as jdb:
        card = _cards(jdb, 1)[0]
        text = ticket_text(card)
        card.nature = "regle_manquante"
        rule = ticket_text(card)
        jdb.rollback()
    if set(FRAMES) != set(CARD_NATURES) or FRAMES["regle_manquante"][0] not in rule or FRAMES["nouvelle_sorte"][0] in rule \
            or not rule.startswith("J'ouvre un ticket : Ajouter une règle manquante"):
        fail(f"DC3: a missing rule is asked as {rule[:120]!r}")
    for needle in ("« demande 0 »", "Aestia", "jour 4", "« Le passage. »", "Compris.", "Raison.", "Annuler un effet",
                   *(k.label.lower() for k in DESK_KINDS)):
        if needle not in text:
            fail(f"DC3: the text lacks {needle!r}")


def rule_dc4() -> None:
    page, cards, store = ((CREATION / n).read_text(encoding="utf-8")
                          for n in ("Dashboard.svelte", "DeskCards.svelte", "dashboard.svelte.js"))
    if '<div class="dashboard">\n  <DeskCards />' not in page:
        fail("DC4: Dashboard.svelte does not mount <DeskCards /> first")
    for needle in ("c.request", "c.understood", "c.reason", "c.imagined_kind", ">Accepté<", ">Refusé<",
                   "Copier pour Claude", "c.ticket_text"):
        if needle not in cards:
            fail(f"DC4: DeskCards.svelte lacks {needle!r}")
    if "desk/" in store:
        fail("DC4: dashboard.svelte.js names the desk")
    if not any("Demandes du guichet" in a.read_text(encoding="utf-8", errors="replace") for a in ASSETS.glob("*.js")):
        fail("DC4: no built asset carries the cards (rebuild)")


def main() -> None:
    try:
        os.environ["WORLD_ENGINE_DATABASE_URL"] = f"sqlite:///{pathlib.Path(tempfile.mkdtemp()) / 'check.db'}"
        os.environ["WORLD_ENGINE_ENV"] = "test"
        sys.path.insert(0, str(da.ROOT / "src"))
        from fastapi.testclient import TestClient

        from world_engine.cockpit.app import app

        client = TestClient(app, base_url="http://127.0.0.1")
        for rule, args in ((rule_dc1, (client,)), (rule_dc2, (client,)), (rule_dc3, ()), (rule_dc4, ())):
            try:
                rule(*args)
            except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
                fail(f"{rule.__name__} crashed: {exc!r}")
    except Exception as exc:  # noqa: BLE001
        fail(f"setup crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: desk_cards -- DC1-DC4: the cards, their answer from prod too, the text to paste, the page")


if __name__ == "__main__":
    main()
