"""Static fail-safe checks that keep the site ready for Crossref, the ISSN
Center and indexers. Each test guards a reason an application can be held,
questioned or refused. Run locally with:

    python3 -m unittest discover -s tests -v

Standard library only, so it runs anywhere with Python 3.
"""

import glob
import html.parser
from html import unescape
import json
import os
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://auggie-health-inc.github.io"

# Flip these only when the fact is true (membership active, ISSN assigned).
CROSSREF_MEMBER = True
CROSSREF_PREFIX = "10.84068"
REGISTERED_ARTICLE_DOIS = {}  # populate only after deposit acceptance and resolution
ISSN = None  # e.g. "1234-5678" once assigned

HTML_FILES = sorted(
    glob.glob(os.path.join(ROOT, "*.html"))
    + glob.glob(os.path.join(ROOT, "articles", "*", "index.html"))
)
ARTICLES = sorted(glob.glob(os.path.join(ROOT, "articles", "*", "index.html")))


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def rel(path):
    return os.path.relpath(path, ROOT)


class LinkMeta(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs, self.meta, self.ids, self.jsonld = [], [], set(), []
        self._in_ld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if tag in ("a", "link") and a.get("href"):
            self.hrefs.append(a["href"])
        if tag in ("img", "script") and a.get("src"):
            self.hrefs.append(a["src"])
        if tag == "meta" and a.get("name"):
            self.meta.append((a["name"], a.get("content", "")))
        if tag == "script" and a.get("type") == "application/ld+json":
            self._in_ld = True
            self.jsonld.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_ld = False

    def handle_data(self, data):
        if self._in_ld:
            self.jsonld[-1] += data


def parse(path):
    p = LinkMeta()
    p.feed(read(path))
    return p


def visible_text(path):
    t = read(path)
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", unescape(t))


def local_target(href, page):
    """Map a same-site href to a file path, or None if external."""
    href = href.split("#")[0].split("?")[0]
    if not href:
        return page
    if href.startswith(SITE):
        href = href[len(SITE):] or "/"
    elif re.match(r"^[a-z]+:", href) or href.startswith("//"):
        return None
    if href.startswith("/"):
        path = os.path.join(ROOT, href.lstrip("/"))
    else:
        path = os.path.join(os.path.dirname(page), href)
    if href.endswith("/") or os.path.isdir(path):
        path = os.path.join(path, "index.html")
    return os.path.normpath(path)


class TestNoMisrepresentation(unittest.TestCase):
    """Crossref declines or revokes members who misrepresent themselves."""

    BANNED_UNTIL_MEMBER = [
        r"Crossref member\b(?! ?ship in preparation)",
    ]
    # Membership alone registers no DOI: these stay banned until an article DOI is registered
    # (REGISTERED_ARTICLE_DOIS), whatever CROSSREF_MEMBER says.
    BANNED_UNTIL_DOI = [
        r"registered with Crossref and",
        r"\bDOI:? registered with Crossref",
        r"assigned a permanent Crossref DOI",
        r"Permanent Crossref DOIs",
        r"has a permanent Crossref DOI",
        r"\bpermanent(ly)? (DOIs?|findable)\b",
        r"earns a permanent DOI",
        r"with its own citable DOI",
        r"(?<!designed to be )\bitself citable\b",
        r"\bopen citable review\b",
        r">(Article|Open review) \u00b7 DOI<",     # SVG labels must not show a DOI as held
        r"DOI registration:\s*(</strong>\s*)?completed",
        r"(?<!not yet )\bhave registered DOIs\b",
        r"\bDOIs? registered\b(?! yet)",
        r"doi\.org/10\.84068",                     # our prefix is not a resolvable DOI
    ]
    BANNED_ALWAYS = [
        r"ISSN pending",          # implies an application we cannot show
        r"Archived at \w+\.",     # preservation claims need a working link
        r"\bindexed (in|by|for)\b",  # no database indexes us yet
        r"\bnothing publishes without\b",   # the founder article published ahead of review
        r"(?-i:\bEach article is reviewed\b)",    # policy must not state review as done
        r"intake \(form or email\)",        # no intake exists until an address is published
        r"Unsubscribe in one click",          # a newsletter behaviour we cannot show
        r"project's issue tracker</p>",      # contact must be a working link
        r"available for reuse",              # nothing is linked for reuse
        r"\boperates\b[^.]{0,40}peer review",  # no review has run yet
        r"(?-i:\bsigns every\b)",            # no independent editor yet
        r"\bwe run in practice\b",
        r"\bhuman final review\b",
        r"\bprofile on our (board|network)",  # no such page exists
        r"\bfor the long term\b",            # no preservation arrangement yet
        r"\bwhich is stable\b",
        r"\bexperts? land\b",
        r"\bproduces the\b[^.]{0,40}feedback",
    ]

    def files(self):
        return HTML_FILES + [os.path.join(ROOT, f) for f in ("llms.txt", "feed.xml", "README.md")]

    def test_no_crossref_claims_before_membership(self):
        if CROSSREF_MEMBER:
            self.skipTest("membership active")
        for f in self.files():
            text = visible_text(f) + " " + read(f)
            for pat in self.BANNED_UNTIL_MEMBER:
                self.assertIsNone(re.search(pat, text, re.I), f"{rel(f)} claims Crossref status: /{pat}/")

    def test_no_doi_claims_before_registration(self):
        if REGISTERED_ARTICLE_DOIS:
            self.skipTest("article DOIs registered; per-article checks apply")
        for f in self.files() + [os.path.join(ROOT, "assets", "og-card.txt")]:
            text = (visible_text(f) + " " + read(f)) if f.endswith(".html") else read(f)
            for pat in self.BANNED_UNTIL_DOI:
                self.assertIsNone(re.search(pat, text, re.I), f"{rel(f)} claims a DOI that is not registered: /{pat}/")

    def test_unregistered_dois_are_stated(self):
        if REGISTERED_ARTICLE_DOIS:
            self.skipTest("article DOIs registered")
        for name in ("about.html", "llms.txt", "README.md") + tuple(rel(a) for a in ARTICLES):
            text = re.sub(r"\s+", " ", visible_text(os.path.join(ROOT, name)) if name.endswith(".html") else read(os.path.join(ROOT, name)))
            self.assertRegex(text, r"(?i)not yet registered|not yet completed|do not yet have registered DOIs|has been registered; no ISSN|No journal-title or article DOI has been registered",
                             f"{name} must say DOIs are not yet registered")

    def test_share_image_text_is_declared(self):
        import hashlib
        side = read(os.path.join(ROOT, "assets", "og-card.txt"))
        m = re.search(r"^sha256: ([0-9a-f]{64})$", side, re.M)
        self.assertIsNotNone(m, "assets/og-card.txt must record the image hash")
        with open(os.path.join(ROOT, "assets", "og-card.png"), "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
        self.assertEqual(digest, m.group(1), "og-card.png changed: update assets/og-card.txt to the new image's text and hash")

    def test_no_unprovable_claims(self):
        for f in self.files():
            text = visible_text(f)
            for pat in self.BANNED_ALWAYS:
                self.assertIsNone(re.search(pat, text, re.I), f"{rel(f)} has unprovable claim /{pat}/")

    def test_no_doi_shown_for_our_unregistered_articles(self):
        # Membership does not register a journal or an article DOI.
        for f in ARTICLES:
            if rel(f) in REGISTERED_ARTICLE_DOIS:
                continue
            p = parse(f)
            for name, content in p.meta:
                self.assertNotEqual(name, "citation_doi", f"{rel(f)} shows a DOI before registration")
                if name in ("DC.identifier", "prism.doi"):
                    self.assertNotIn("10.", content, f"{rel(f)} {name} carries a DOI before registration")
            for block in p.jsonld:
                self.assertNotRegex(block, r"doi\.org/10\.|\"10\.\d{4,9}/", f"{rel(f)} JSON-LD carries a DOI before registration")
            t = read(f)
            body = t[:t.find('id="references"')] if 'id="references"' in t else t
            self.assertNotRegex(body, r"doi\.org/10\.", f"{rel(f)} shows a DOI link outside its references")

    def test_active_membership_is_not_a_registered_doi(self):
        self.assertTrue(CROSSREF_MEMBER)
        for name in ("index.html", "about.html", "README.md", "llms.txt"):
            self.assertIn(CROSSREF_PREFIX, read(os.path.join(ROOT, name)))
        for f in self.files():
            t = visible_text(f) + " " + read(f)
            self.assertNotRegex(t, r"(?i)membership in preparation|preparing to join Crossref|once (our|the publisher.s) Crossref membership is active")
            if not REGISTERED_ARTICLE_DOIS:
                self.assertNotRegex(t, re.escape(CROSSREF_PREFIX) + r"/")

    def test_issn_only_when_assigned(self):
        for f in HTML_FILES:
            text = visible_text(f)
            text_no_orcid = re.sub(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b", " ", text)  # ORCIDs are not ISSNs
            found = re.findall(r"\b\d{4}-\d{3}[\dX]\b", text_no_orcid)
            found = [x for x in found if not re.match(r"^(19|20)\d\d-", x)]  # skip dates
            if ISSN is None:
                self.assertIn("ISSN not yet assigned", text, f"{rel(f)} must state ISSN status")
                self.assertEqual(found, [], f"{rel(f)} shows an ISSN-like number before one is assigned: {found}")
            else:
                self.assertIn(ISSN, text, f"{rel(f)} must show the ISSN")
                self.assertEqual(set(found), {ISSN}, f"{rel(f)} shows a number other than our ISSN: {found}")

    def test_review_status_stated_on_every_article(self):
        for f in ARTICLES:
            text = visible_text(f)
            self.assertRegex(text, r"Review( status)?:", f"{rel(f)} must state its review status")
            if re.search(r"Not yet peer reviewed|pending independent review", text, re.I):
                # Policy must allow and explain publishing ahead of review.
                self.assertIn("Not yet peer reviewed", visible_text(os.path.join(ROOT, "editorial-policy.html")))


class TestPdfMatchesPage(unittest.TestCase):
    """The PDF is a landing-page asset; it must not carry claims the page dropped."""

    def test_pdf_has_no_stale_claims(self):
        import shutil, subprocess
        if not shutil.which("pdftotext"):
            self.skipTest("pdftotext not installed")
        pats = TestNoMisrepresentation.BANNED_ALWAYS + (
            [] if CROSSREF_MEMBER else TestNoMisrepresentation.BANNED_UNTIL_MEMBER
        ) + ([] if REGISTERED_ARTICLE_DOIS else TestNoMisrepresentation.BANNED_UNTIL_DOI) + [
            r"(?i)once (our |the publisher.s )?(Crossref )?membership (is|becomes) active"] + [r"\bdoi:\s*10\.", r"Pending independent review", r"Zenodo"]
        for f in ARTICLES:
            for name, content in parse(f).meta:
                if name != "citation_pdf_url":
                    continue
                pdf = local_target(content, f)
                text = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True, check=True).stdout
                text = re.sub(r"\s+", " ", text)
                for pat in pats:
                    self.assertIsNone(re.search(pat, text, re.I), f"{rel(pdf)} has stale claim /{pat}/")
                if ISSN is None:
                    self.assertIn("ISSN not yet assigned", text, f"{rel(pdf)} must state ISSN status")
                self.assertIn("Not yet peer reviewed", text, f"{rel(pdf)} must state review status like its page")
                if rel(f) not in REGISTERED_ARTICLE_DOIS:
                    self.assertRegex(text, r"DOI\s+not yet registered")
                    self.assertIn("Permalink & citation", text)
                    self.assertNotRegex(text, re.escape(CROSSREF_PREFIX) + r"/")


class TestDoiDisplay(unittest.TestCase):
    """Crossref display guidelines: full https://doi.org/ links, no doi: prefix."""

    def test_no_doi_prefix_or_dx(self):
        for f in HTML_FILES:
            text = read(f)
            self.assertIsNone(re.search(r"\bdoi:\s*10\.", text, re.I), f"{rel(f)} uses doi: prefix")
            self.assertNotIn("dx.doi.org", text, f"{rel(f)} uses dx.doi.org")
            self.assertNotIn("http://doi.org", text, f"{rel(f)} uses http DOI link")

    def test_reference_dois_are_links(self):
        for f in ARTICLES:
            t = read(f)
            refs = t[t.find('id="references"'):]
            for m in re.finditer(r"10\.\d{4,9}/[^\s<\"]+", refs):
                start = max(0, m.start() - 16)
                self.assertIn("doi.org/", refs[start:m.start()], f"{rel(f)} reference DOI not a https://doi.org link: {m.group(0)}")


class TestArticleMetadata(unittest.TestCase):
    """What Crossref deposits, Google Scholar and DOAJ harvest from a landing page."""

    REQUIRED = [
        "citation_title", "citation_author", "citation_publication_date",
        "citation_journal_title", "citation_publisher", "citation_pdf_url",
        "citation_abstract_html_url", "citation_language", "DC.rights",
    ]

    def test_required_meta(self):
        self.assertTrue(ARTICLES, "no articles found")
        for f in ARTICLES:
            names = [n for n, _ in parse(f).meta]
            for r in self.REQUIRED:
                self.assertIn(r, names, f"{rel(f)} missing {r}")

    def test_author_names_have_no_degrees(self):
        for f in ARTICLES:
            for name, content in parse(f).meta:
                if name in ("citation_author", "DC.creator"):
                    self.assertNotRegex(content, r"\b(MD|DO|PhD|MS|MSc|MBBS)\b", f"{rel(f)} {name} has degrees: {content}")

    def test_dates_iso(self):
        for f in ARTICLES:
            for name, content in parse(f).meta:
                if name.endswith("_date") or name == "DC.date":
                    self.assertRegex(content, r"^\d{4}-\d{2}-\d{2}$", f"{rel(f)} {name}")

    def test_jsonld_valid(self):
        for f in HTML_FILES:
            for block in parse(f).jsonld:
                json.loads(block)

    def test_license_and_pdf_present(self):
        for f in ARTICLES:
            t = read(f)
            self.assertIn("https://creativecommons.org/licenses/by/4.0/", t)
            for name, content in parse(f).meta:
                if name == "citation_pdf_url":
                    self.assertTrue(os.path.exists(local_target(content, f)), f"{rel(f)} PDF missing")

    def test_unique_landing_page_and_canonical(self):
        seen = set()
        for f in ARTICLES:
            canon = re.search(r'<link rel="canonical" href="([^"]+)"', read(f))
            self.assertIsNotNone(canon, f"{rel(f)} needs a canonical URL")
            self.assertNotIn(canon.group(1), seen)
            seen.add(canon.group(1))
            self.assertEqual(local_target(canon.group(1), f), os.path.normpath(f))


class TestPublisherIdentity(unittest.TestCase):
    """Crossref and the ISSN Center check who publishes and how to reach them."""

    def test_publisher_named_on_every_page(self):
        for f in HTML_FILES:
            self.assertIn("Auggie Health Inc.", visible_text(f), f"{rel(f)} must name the publisher")

    def test_masthead_on_about(self):
        text = visible_text(os.path.join(ROOT, "about.html"))
        for needle in ("Publisher:", "Auggie Health Inc.", "Omaha, Nebraska", "Founding Editor", "Editorial Board", "ISSN", "Contact:"):
            self.assertIn(needle, text)
        # One legal publisher: no person is labelled publisher.
        self.assertNotRegex(text, r"Editor and Publisher", "masthead names a person as publisher")
        about = read(os.path.join(ROOT, "about.html"))
        self.assertRegex(about, r"Contact:</strong>[^\n]*<a href=\"(https://|mailto:)", "about.html needs a working contact link")

    def test_contact_email_fees_and_preservation_stated(self):
        # Crossref and DOAJ reviewers look for a direct contact, a fee statement and a preservation statement.
        about = read(os.path.join(ROOT, "about.html"))
        self.assertRegex(about, r"Contact:</strong>[^\n]*<a href=\"mailto:[^\"]+@[^\"]+\"", "about.html needs a contact email")
        text = visible_text(os.path.join(ROOT, "about.html"))
        self.assertRegex(text, r"Fees:\s*none", "about.html must state that authors and readers pay nothing")
        self.assertRegex(text, r"Preservation:[^\n]*not (yet in place|an independent archive)", "preservation must not claim an archive service that does not exist")

    def test_crossref_status_matches_the_application(self):
        # Membership status must match CROSSREF_MEMBER: no stale "preparing" or "applied" wording once
        # active, and no membership claim before it is.
        for f in HTML_FILES + [os.path.join(ROOT, n) for n in ("README.md", "llms.txt", "feed.xml")]:
            text = read(f)
            self.assertNotRegex(text, r"(?i)membership in preparation|preparing to join Crossref", f"{rel(f)} still says Crossref membership is only in preparation")
            if CROSSREF_MEMBER:
                self.assertNotRegex(text, r"(?i)membership (applied for|not yet active|pending)|applied (to join|for) Crossref|awaiting Crossref|Crossref (application|approval) pending|pending Crossref|once (our |the publisher.s )?(Crossref )?membership (is|becomes) active", f"{rel(f)} still says Crossref membership is pending")
            else:
                self.assertNotRegex(text, r"(?i)\b(is|are|became|now) (a )?(Crossref member|member of Crossref)|membership (is )?(approved|accepted|granted|active)", f"{rel(f)} claims Crossref membership before approval")

    def test_no_unconfirmed_credentials(self):
        # Only facts the owner gave: names, degrees, ORCIDs, roles. No specialties or job titles.
        for f in HTML_FILES:
            self.assertNotIn("Neurolog", read(f), f"{rel(f)} states a specialty the owner has not confirmed")
            for block in parse(f).jsonld:
                self.assertNotIn("jobTitle", block, f"{rel(f)} JSON-LD states a job title the owner has not confirmed")

    def test_feed_author_matches_article(self):
        feed = read(os.path.join(ROOT, "feed.xml"))
        self.assertNotRegex(feed, r"<author><name>[^<]*\b(MD|DO|PhD|MS)\b", "feed author names must not carry degrees")

    def test_policies_present(self):
        pol = visible_text(os.path.join(ROOT, "editorial-policy.html"))
        for needle in ("Review model", "Conflict of interest", "AI-assistance disclosure",
                       "retract", "withdraw", "Research ethics"):
            self.assertIn(needle.lower(), pol.lower(), f"editorial policy missing {needle}")
        self.assertIn("CC BY 4.0", visible_text(os.path.join(ROOT, "author-guidelines.html")))


class TestSiteIntegrity(unittest.TestCase):
    """Broken links and stale crawl files are what reviewers notice first."""

    def test_internal_links_resolve(self):
        for f in HTML_FILES:
            p = parse(f)
            for href in p.hrefs:
                target = local_target(href, f)
                if target is None:
                    continue
                self.assertTrue(os.path.exists(target), f"{rel(f)} broken link {href}")
                frag = href.split("#")[1] if "#" in href else None
                if frag and target.endswith(".html"):
                    self.assertIn(frag, parse(target).ids, f"{rel(f)} broken anchor {href}")

    def test_sitemap_lists_every_page_and_only_real_ones(self):
        tree = ET.parse(os.path.join(ROOT, "sitemap.xml"))
        locs = {e.text for e in tree.iter() if e.tag.endswith("loc")}
        for loc in locs:
            self.assertTrue(os.path.exists(local_target(loc, os.path.join(ROOT, "index.html"))), loc)
        listed = {os.path.normpath(local_target(l, os.path.join(ROOT, "index.html"))) for l in locs}
        for f in HTML_FILES:
            self.assertIn(os.path.normpath(f), listed, f"{rel(f)} missing from sitemap")

    def test_feed_has_every_article(self):
        feed = read(os.path.join(ROOT, "feed.xml"))
        ET.fromstring(feed)
        for f in ARTICLES:
            self.assertIn("/" + rel(f).replace(os.sep, "/"), feed, f"{rel(f)} missing from feed")

    def test_robots_sitemap_absolute(self):
        robots = read(os.path.join(ROOT, "robots.txt"))
        for line in robots.splitlines():
            if line.lower().startswith("sitemap:"):
                self.assertRegex(line, r"^Sitemap:\s*https://", "robots.txt Sitemap must be an absolute URL")

    def test_no_placeholders(self):
        for f in HTML_FILES + [os.path.join(ROOT, "robots.txt"), os.path.join(ROOT, "llms.txt")]:
            text = read(f)
            for pat in (r"TODO", r"TBD", r"lorem ipsum", r"example\.com/", r"<domain>", r"XXXX"):
                self.assertIsNone(re.search(pat, text, re.I), f"{rel(f)} has placeholder /{pat}/")


if __name__ == "__main__":
    unittest.main()
