"""The shared Auggie shell on the Journal pages (agent-board #177).

Static checks only; the browser checks are scripts/smoke_launcher.mjs,
scripts/smoke_release.mjs and the auggie-ui-conformance suite (C1 to C13).
"""
import hashlib
import json
import re
import shutil
from datetime import datetime
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "scripts/auggie-shell/journal.json").read_text())
PAGES = [p["file"] for p in CONFIG["pages"]]
REGISTRY = json.loads((ROOT / "auggie-apps.v2.json").read_text())
FOOTER_MARKERS = ["changelog", "report-bug", "last-bug", "style-guide", "narration-guide"]


class Shell(HTMLParser):
    """Collects data-auggie markers and GitHub links outside the allow-list."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr", "path", "circle", "rect"}

    def __init__(self):
        super().__init__()
        self.stack, self.markers, self.stray_github, self.tiles = [], [], [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        allowed = "github" in (a.get("data-auggie-allow") or "").split() or any(self.stack)
        if a.get("data-auggie"):
            self.markers.append(a["data-auggie"])
        href = a.get("href") or ""
        if tag == "a" and "github.com" in href.split("/")[2:3] and not allowed:
            self.stray_github.append(href)
        if a.get("data-app-id") and "au-menu-item" in (a.get("class") or ""):
            self.tiles.append((a["data-app-id"], href or a.get("aria-current")))
        if tag not in self.VOID:
            self.stack.append(allowed)
            self.classes = getattr(self, "classes", []) + [a.get("class") or ""]

    def handle_endtag(self, tag):
        if tag not in self.VOID and self.stack:
            self.stack.pop()
            self.classes.pop()


def parse(rel):
    p = Shell()
    p.classes = []
    p.feed((ROOT / rel).read_text())
    return p


class AuggieShellTests(unittest.TestCase):
    def test_generated_regions_are_current(self):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        run = subprocess.run(["node", "scripts/auggie-shell/apply.mjs", "--check"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_every_page_carries_bar_footer_and_one_breadcrumb_below_home(self):
        for page in CONFIG["pages"]:
            with self.subTest(page=page["file"]):
                p = parse(page["file"])
                self.assertEqual(p.markers.count("bar"), 1)
                self.assertEqual(p.markers.count("footer"), 1)
                for m in ("home", "mark", "name", "launcher", *FOOTER_MARKERS):
                    self.assertIn(m, p.markers)
                self.assertEqual(p.markers.count("crumbs"), 1 if page.get("crumb") else 0)

    def test_launcher_tiles_match_the_registry(self):
        # A to Z whatever the order in the file; the Journal itself is marked, not linked.
        ordered = sorted(REGISTRY["apps"], key=lambda a: a["label"].casefold())
        expected = [(a["id"], "page" if a["id"] == "journal" else a["url"]) for a in ordered]
        for rel in PAGES:
            with self.subTest(page=rel):
                self.assertEqual(parse(rel).tiles, expected)

    def test_vendored_files_match_the_lock(self):
        lock = json.loads((ROOT / "scripts/auggie-shell/auggie-ui.lock.json").read_text())
        for name, digest in lock["files"].items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest,
                                 "edit it in Auggie-Strategy brand/web/shell-pilot, not here")

    def test_no_stray_github_links(self):
        for rel in PAGES:
            with self.subTest(page=rel):
                self.assertEqual(parse(rel).stray_github, [])

    def test_old_header_and_launcher_script_are_gone(self):
        for rel in PAGES:
            text = (ROOT / rel).read_text()
            with self.subTest(page=rel):
                self.assertNotIn('<header class="site">', text)
                self.assertNotIn("/assets/auggie-apps.js", text)
                self.assertIn('/assets/auggie-ui/auggie-ui.v1.mjs', text)

    def test_version_and_publication_are_honest(self):
        self.assertRegex(CONFIG["version"], r"^v\d+\.\d+\.\d+$")
        self.assertNotIn("lastVerifiedPublication", CONFIG, "Last pub must come from release.json, not a typed date")
        text = (ROOT / "index.html").read_text()
        self.assertIn("Last verified publication", text)

    def test_last_pub_is_not_older_than_the_release_record(self):
        release = json.loads((ROOT / "scripts/auggie-shell/release.json").read_text())
        self.assertRegex(release["source"], r"^https://api\.github\.com/repos/Auggie-Health-Inc/auggie-health-inc\.github\.io/deployments/\d+/statuses$")
        recorded = datetime.fromisoformat(release["publishedAt"].replace("Z", "+00:00"))
        for rel in PAGES:
            stamps = re.findall(r'<time data-auggie="last-pub" datetime="([^"]+)"', (ROOT / rel).read_text())
            with self.subTest(page=rel):
                self.assertEqual(len(stamps), 1)
                shown = datetime.fromisoformat(stamps[0].replace("Z", "+00:00"))
                self.assertGreaterEqual(shown, recorded, f"{rel} shows {stamps[0]}, older than the release record")

    def test_footer_lists_the_same_services_as_the_launcher(self):
        for rel in PAGES:
            html = (ROOT / rel).read_text()
            bar = re.search(r"<auggie-bar.*?</auggie-bar>", html, re.S).group(0)
            foot = re.search(r"<auggie-footer.*?</auggie-footer>", html, re.S).group(0)
            launcher = re.findall(r'data-app-id="([^"]+)"', bar)
            with self.subTest(page=rel):
                self.assertEqual(sorted(launcher), sorted(a["id"] for a in REGISTRY["apps"]))
                self.assertEqual(re.findall(r'data-app-id="([^"]+)"', foot), [i for i in launcher if i != "journal"])

if __name__ == "__main__":
    unittest.main()
