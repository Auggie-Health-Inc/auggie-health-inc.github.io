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
KNOWN = {row["id"]: row["url"] for row in V1["apps"]}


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
        self.assertEqual(V2["apps"], V1["apps"])
        self.assertNotIn("app_capacity", V2)

    def test_tenth_reviewed_service_is_allowed_not_published(self):
        doc = copy.deepcopy(V2)
        url = "https://example.invalid/"
        doc["apps"].append(dict(id="test-fixture", label="Test fixture", icon="test-icon", url=url, audience="public"))
        self.assertEqual(len(validated(doc, {**KNOWN, "test-fixture": url})), 10)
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
