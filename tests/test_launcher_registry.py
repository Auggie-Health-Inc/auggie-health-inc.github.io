"""Migration contract: a nine-dot trigger is not a nine-app limit."""
import copy
import json
import re
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
V1 = json.loads((ROOT / "auggie-apps.v1.json").read_text())
V2 = json.loads((ROOT / "auggie-apps.v2.json").read_text())
# Reviewed public destinations (agent-board #182 adds Listen and Pilgrim,
# #183 moves Forge to its own host). These must stay listed at these addresses.
KNOWN = {
    "buddy": "https://auggiehealth.us/",
    "epiphany": "https://apps.apple.com/us/app/auggie-epiphany/id6743134418",
    "forge": "https://forge.auggiehealth.info/",
    "healer": "https://healer.auggiehealth.info/",
    "home": "https://home.auggiehealth.info/",
    "journal": "https://auggie-health-inc.github.io/",
    "labs": "https://labs.auggiehealth.info/",
    "listen": "https://listen.auggiehealth.info/",
    "lumen": "https://lumen.auggiehealth.info/",
    "oddsball": "https://oddsball.club/",
    "pilgrim": "https://pilgrim.auggiehealth.info/",
}
# The v1 feed is a frozen nine-tile snapshot for older clients.
V1_IDS = {"buddy", "epiphany", "forge", "healer", "home", "journal", "labs", "lumen", "oddsball"}


# A new app needs only its own entry in auggie-apps.v2.json: any position, any
# number of apps. Same rules as the shared menu (Auggie-Strategy
# brand/web/shell-pilot/MENU.md), which sorts the names itself.
HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?\.auggiehealth\.info"
                  r"|auggiehealth\.us|auggie-health-inc\.github\.io|oddsball\.club)")
ICONS = {"app", "anvil", "book-open", "calendar", "chart", "chat", "clipboard", "compass", "cube", "dice", "flask",
         "globe", "headphones", "heart-pulse", "house", "notebook", "people", "share", "sigma", "suitcase"}
PLAIN = re.compile(r"[^\W_](?:[^\W_]|[ .,'’&+()!?-])*")


def plain(value, limit):
    return bool(PLAIN.fullmatch(value)) and len(value) <= limit and value == value.strip()


def validated(document, pinned):
    if (set(document) != {"version", "columns", "show_current", "apps"} or document["version"] != 2
            or document["columns"] != 3 or type(document["show_current"]) is not bool):
        raise ValueError("unexpected schema")
    ids, labels = set(), set()
    for app in document["apps"]:
        if set(app) - {"description"} != {"id", "label", "icon", "url", "audience"}:
            raise ValueError("unexpected field")
        ident, label, target = app["id"], app["label"], urlsplit(app["url"])
        if (not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", ident) or ident in ids
            or not plain(label, 36) or label.casefold() in labels
            or not plain(app.get("description", "x"), 60)
            or app["icon"] not in ICONS or app["audience"] != "public"
            or target.scheme != "https" or target.query or target.fragment):
            raise ValueError("unsafe entry")
        if ident in pinned:
            if app["url"] != pinned[ident]:
                raise ValueError("a reviewed app moved")
        elif not HOST.fullmatch(target.netloc) or not re.fullmatch(r"/(?:[a-z0-9-]+/)?", target.path):
            raise ValueError("not on an approved Auggie host")
        ids.add(ident)
        labels.add(label.casefold())
    if not pinned.keys() <= ids:
        raise ValueError("a reviewed app is missing")
    return ids


class RegistryTests(unittest.TestCase):
    def test_migration_keeps_all_verified_links(self):
        self.assertLessEqual(KNOWN.keys(), validated(V2, KNOWN))
        self.assertNotIn("app_capacity", V2)

    def test_v1_stays_a_nine_tile_snapshot_of_v2(self):
        self.assertEqual(V1["app_capacity"], 9)
        self.assertEqual({a["id"] for a in V1["apps"]}, V1_IDS)
        by_id = {a["id"]: a for a in V2["apps"]}
        self.assertEqual(V1["apps"], [{k: by_id[a["id"]][k] for k in a} for a in V1["apps"]])

    def test_a_new_app_can_go_anywhere_and_there_is_no_limit(self):
        for at in (0, 4, len(V2["apps"])):
            doc = copy.deepcopy(V2)
            doc["apps"][at:at] = [dict(id=f"fixture-{i}", label=f"Fixture {i}", icon="app", audience="public",
                                       url=f"https://fixture-{i}.auggiehealth.info/") for i in range(30)]
            with self.subTest(at=at):
                self.assertEqual(len(validated(doc, KNOWN)), len(V2["apps"]) + 30)

    def test_rejects_a_new_app_off_auggie_hosts_or_with_markup(self):
        good = dict(id="fixture", label="Fixture", icon="app", audience="public", url="https://fixture.auggiehealth.info/")
        self.assertIn("fixture", validated({**V2, "apps": [good, *V2["apps"]]}, KNOWN))
        for change in ({"url": "https://example.invalid/"}, {"url": "http://fixture.auggiehealth.info/"},
                       {"url": "https://fixture.auggiehealth.info/a/b/"}, {"url": "https://x@fixture.auggiehealth.info/"},
                       {"label": "<b>x</b>"}, {"label": "HOME"}, {"icon": "rocket"}, {"description": "<i>x</i>"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validated({**V2, "apps": [{**good, **change}, *V2["apps"]]}, KNOWN)

    def test_old_forge_path_is_no_longer_approved(self):
        doc = copy.deepcopy(V2)
        next(a for a in doc["apps"] if a["id"] == "forge")["url"] = "https://auggiehealth.us/forge/"
        with self.assertRaises(ValueError):
            validated(doc, KNOWN)

    def test_rejects_private_or_changed_destinations(self):
        for field, value in [("audience", "private"), ("url", "https://home.auggiehealth.info/?token=fixture"), ("id", "home")]:
            doc = copy.deepcopy(V2)
            doc["apps"][2][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validated(doc, KNOWN)


if __name__ == "__main__":
    unittest.main()
