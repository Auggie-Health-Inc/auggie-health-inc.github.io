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
# #183 moves Forge to its own host). Nothing else may be listed in v2.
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


def validated(document, approved):
    if set(document) != {"version", "columns", "apps"} or document["version"] != 2 or document["columns"] != 3:
        raise ValueError("unexpected schema")
    ids, labels, icons = set(), [], set()
    for app in document["apps"]:
        if set(app) != {"id", "label", "icon", "url", "audience"}:
            raise ValueError("unexpected field")
        ident, label, icon = (app[k] for k in ("id", "label", "icon"))
        target = urlsplit(app["url"])
        if (not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", ident)
            or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", icon)
            or not label.strip() or len(label) > 60
            or ident in ids or icon in icons or app["url"] != approved.get(ident)
            or target.scheme != "https" or not target.hostname
            or target.username or target.password or target.query or target.fragment
            or app["audience"] != "public"):
            raise ValueError("unsafe or unapproved entry")
        ids.add(ident)
        labels.append(label.casefold())
        icons.add(icon)
    if ids != approved.keys() or labels != sorted(set(labels)):
        raise ValueError("wrong inventory or order")
    return ids


class RegistryTests(unittest.TestCase):
    def test_migration_keeps_all_verified_links(self):
        self.assertEqual(validated(V2, KNOWN), KNOWN.keys())
        self.assertNotIn("app_capacity", V2)

    def test_v2_lists_eleven_reviewed_services(self):
        self.assertEqual(len(V2["apps"]), 11)
        self.assertEqual([a["id"] for a in V2["apps"] if a["id"] in ("listen", "pilgrim")], ["listen", "pilgrim"])
        self.assertEqual(next(a for a in V2["apps"] if a["id"] == "forge")["url"], "https://forge.auggiehealth.info/")

    def test_v1_stays_a_nine_tile_snapshot_of_v2(self):
        self.assertEqual(V1["app_capacity"], 9)
        self.assertEqual({a["id"] for a in V1["apps"]}, V1_IDS)
        self.assertEqual(V1["apps"], [a for a in V2["apps"] if a["id"] in V1_IDS])

    def test_another_reviewed_service_is_allowed_not_published(self):
        doc = copy.deepcopy(V2)
        url = "https://example.invalid/"
        doc["apps"].append(dict(id="test-fixture", label="Test fixture", icon="test-icon", url=url, audience="public"))
        doc["apps"].sort(key=lambda a: a["label"].casefold())
        self.assertEqual(len(validated(doc, {**KNOWN, "test-fixture": url})), 12)
        with self.assertRaises(ValueError):
            validated(doc, KNOWN)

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
