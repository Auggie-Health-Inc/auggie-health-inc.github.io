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
import unicodedata
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://auggie-health-inc.github.io"

# Flip these only when the fact is true (membership active, ISSN assigned).
CROSSREF_MEMBER = True
CROSSREF_PREFIX = "10.84068"
REGISTERED_ARTICLE_DOIS = {}  # {"articles/<slug>/index.html": "10.84068/<suffix>"}, added only after the deposit
                             # is accepted and the DOI resolves. A page may then show only the DOI registered for it.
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


# ---------------------------------------------------------------------------
# Everything a reader, harvester or reviewer can see, as normalised text.
# Raw source (meta, JSON-LD, alt text, SVG) and visible text of every page, the
# text files, each share image's sidecar and (when the tools exist) its OCR text,
# and each PDF's text and document info. Claim checks run on all of it.
# ---------------------------------------------------------------------------

TEXT_FILES = ["llms.txt", "feed.xml", "README.md", "robots.txt", "sitemap.xml"]
SLASHES = "\u2215\u2044\u29f8\u2571\uff0f"
DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"


def norm(t):
    t = unicodedata.normalize("NFKC", unescape(t))
    t = re.sub(r"%2[fF]", "/", t)
    t = t.translate({ord(c): "/" for c in SLASHES})
    t = t.translate({ord(c): "-" for c in DASHES})
    return re.sub(r"\s+", " ", t)


def share_images():
    """Local images named in og:image / twitter:image on any page."""
    out = set()
    for f in HTML_FILES:
        for m in re.finditer(r'<meta (?:property|name)="(?:og|twitter):image"\s+content="([^"]+)"', read(f), re.I):
            p = local_target(m.group(1), f)
            if p:
                out.add(p)
    return sorted(out)


def sidecar(img):
    return os.path.splitext(img)[0] + ".txt"


def tool(name):
    import shutil
    return shutil.which(name)


def run(*cmd):
    import subprocess
    return subprocess.run(list(cmd), capture_output=True, text=True, check=True).stdout


def article_pdfs():
    out = []
    for f in ARTICLES:
        for name, content in parse(f).meta:
            if name.lower() == "citation_pdf_url":
                out.append((f, local_target(content, f)))
    return out


def drop_references_html(t):
    i = t.find('id="references"')
    if i < 0:
        return t
    j = t.find("</section>", i)
    return t[:i] + (t[j:] if j > 0 else "")


def drop_references_pdf(t):
    i = t.find(" References [1]")
    if i < 0:
        return t
    j = t.find("Implementation, contact", i)
    return t[:i] + (t[j:] if j > 0 else "")


_CORPUS = None


def corpus():
    """[(label, article_page_or_None, normalised text without reference lists)]"""
    global _CORPUS
    if _CORPUS is not None:
        return _CORPUS
    out = []
    for f in HTML_FILES:
        raw = re.sub(r"<!--.*?-->", " ", read(f), flags=re.S)
        raw = drop_references_html(raw)
        vis = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S)
        vis = re.sub(r"<[^>]+>", " ", vis)
        art = f if f in ARTICLES else None
        out.append((rel(f), art, norm(vis) + " \u2016 " + norm(raw)))
    for n in TEXT_FILES:
        out.append((n, None, norm(read(os.path.join(ROOT, n)))))
    for img in share_images():
        side = re.sub(r"^#.*$|^sha256:.*$", " ", read(sidecar(img)), flags=re.M)
        out.append((rel(sidecar(img)), None, norm(side)))
        if tool("tesseract"):
            out.append((rel(img) + " (OCR)", None, norm(run("tesseract", img, "-", "--psm", "3"))))
    for page, pdf in article_pdfs():
        if tool("pdftotext"):
            out.append((rel(pdf), page, drop_references_pdf(norm(run("pdftotext", pdf, "-")))))
        if tool("pdfinfo"):
            out.append((rel(pdf) + " (document info)", page, norm(run("pdfinfo", pdf))))
    _CORPUS = out
    return out


NEGATION_BEFORE = re.compile(r"\b(not|no|never|until|unless|once|before|yet to|without|planned|will|if|can|may|could|would|eligible)\b", re.I)
NEGATION_AFTER = re.compile(r"^[^.;]{0,40}\b(not yet|once|until|after|when|planned|later)\b", re.I)


def affirmative(pattern, text):
    """Matches of pattern that are not negated or deferred by nearby words."""
    hits = []
    for m in re.finditer(pattern, text, re.I):
        before = text[max(0, m.start() - 40):m.start()]
        before = re.split(r"[.;!?·|]", before)[-1]
        if NEGATION_BEFORE.search(before) or NEGATION_AFTER.search(text[m.end():m.end() + 60]):
            continue
        hits.append(m.group(0))
    return hits


class TestNoMisrepresentation(unittest.TestCase):
    """Crossref declines or revokes members who misrepresent themselves; misusing an
    ISSN or a DOI is a stated ground. These checks read every artifact a harvester sees."""

    # A Crossref membership claim, before membership is active.
    BANNED_UNTIL_MEMBER = [
        r"Crossref member\b(?! ?ship in preparation)",
        r"\bmember of Crossref\b",
        r"membership (is )?(approved|accepted|granted|active)",
    ]
    # Statements that a DOI exists. Membership alone registers no DOI, so these stay
    # banned until REGISTERED_ARTICLE_DOIS has an entry. Matched only when affirmative.
    DOI_CLAIMS = [
        r"\bDOIs?\b[^.;]{0,30}\b(is|are|was|were|has been|have been|now|been)\s+(registered|live|active|minted|deposited|issued|assigned|resolv\w+)\b",
        r"\b(registered|deposited|minted) with Crossref\b",
        r"\b(receives?|received|assigned|gets|get|carr(y|ies)|has|have|had|bears?|earns?)\s+(a|an|its|their|own)?\s*(own\s+)?(registered|permanent|persistent|Crossref|live|active|citable|unique)?\s*(Crossref\s+)?DOIs?\b",
        r"\bwith (its|their) own (citable |Crossref |permanent )?DOIs?\b",
        r"\b(every|all|each)\b[^.;]{0,40}\bDOIs?\b",
        r"\bDOIs?\s*(\u2713|\u2714|\u2611|registered|live)\b",
        r">(Article|Open review) · DOI\s*(<|✓|✔)",
        r"\bregistration\s*(</strong>)?\s*:?\s*(</strong>)?\s*(is\s+)?(complete|completed|done|finished|live|successful)\b",
        r"\bpermanent(ly)? (DOIs?|findable)\b",
        r"\bpersistent identifiers?\b",
        r"\b(itself|is) citable\b(?! network)",
        r"\bopen citable review\b",
    ]
    # Never true for this journal today; each needs evidence before it may appear.
    BANNED_ALWAYS = [
        r"\bISSN pending\b",
        r"\bISSN (applied|application)\b",
        r"(?-i:\b(DOAJ|Scopus|PubMed|PMC|MEDLINE|Embase|EBSCO|ProQuest|Clarivate|COPE|OASPA|Portico|CLOCKSS|LOCKSS|Ulrich)\b)",
        r"\bWeb of Science\b|\bGoogle Scholar\b|\bPubMed Central\b|\bInternet Archive\b|\bimpact factor\b|\bCiteScore\b",
        r"\bindexed\b|\bindexing\s*(:|in\b|by\b|service|partner)",
        r"\b(listed|abstracted|covered|included) (in|by)\b[^.;]{0,30}\b(database|index|directory|library|DOAJ|Scopus|PubMed)",
        r"\barchived?\b[^.;]{0,20}\b(at|in|with|by)\b",
        r"\bmember since\b",
        r"\bsponsor(ed|ing)?\b[^.;]{0,30}\bCrossref\b|\bCrossref\b[^.;]{0,30}\bsponsor",  # membership type not confirmed
        r"\bnothing publishes without\b",
        r"(?-i:\bEach article is reviewed\b)",
        r"intake \(form or email\)",
        r"Unsubscribe in one click",
        r"project's issue tracker</p>",
        r"available for reuse",
        r"\boperates\b[^.]{0,40}peer review",
        r"(?-i:\bsigns every\b)",
        r"\bwe run in practice\b",
        r"\bhuman final review\b",
        r"\bprofile on our (board|network)",
        r"\bfor the long term\b",
        r"\bwhich is stable\b",
        r"\bexperts? land\b",
        r"\bproduces the\b[^.]{0,40}feedback",
    ]
    # Membership is active: no wording may say it is still pending.
    STALE_MEMBERSHIP = [
        r"membership (in preparation|applied for|not yet active|pending|(is )?being (processed|reviewed))",
        r"preparing to join Crossref",
        r"\bapplied (to join|to|for)\b[^.;]{0,20}\bCrossref",
        r"\bawaiting\b[^.;]{0,20}\bCrossref",
        r"Crossref (application|approval|membership)[^.;]{0,20}\b(pending|under review|submitted|in progress|being processed)",
        r"\b(application|approval)\b[^.;]{0,15}\b(pending|under review|being processed)\b",
        r"pending Crossref",
        r"\bonce (we|the publisher)\s+(join|joins|are a member|become|becomes)\b",
        r"\bonce (our |the publisher.s )?(Crossref )?membership (is|becomes) active",
    ]

    def test_no_crossref_claims_before_membership(self):
        if CROSSREF_MEMBER:
            self.skipTest("membership active")
        for label, _, text in corpus():
            for pat in self.BANNED_UNTIL_MEMBER:
                self.assertEqual(affirmative(pat, text), [], f"{label} claims Crossref status: /{pat}/")

    def test_membership_not_described_as_pending(self):
        if not CROSSREF_MEMBER:
            self.skipTest("membership not active")
        for label, _, text in corpus():
            for pat in self.STALE_MEMBERSHIP:
                self.assertIsNone(re.search(pat, text, re.I), f"{label} still describes Crossref membership as pending: /{pat}/")

    def test_no_doi_claims_before_registration(self):
        if REGISTERED_ARTICLE_DOIS:
            self.skipTest("article DOIs registered; the DOI allow-list check still applies")
        for label, _, text in corpus():
            for pat in self.DOI_CLAIMS:
                self.assertEqual(affirmative(pat, text), [], f"{label} claims a DOI that is not registered: /{pat}/")

    def test_only_registered_dois_appear(self):
        # Any DOI-shaped string outside an article's reference list must be one we registered,
        # and an article page or PDF may show only its own registered DOI.
        allowed_all = {d.lower() for d in REGISTERED_ARTICLE_DOIS.values()}
        for label, page, text in corpus():
            own = {REGISTERED_ARTICLE_DOIS[rel(page)].lower()} if page and rel(page) in REGISTERED_ARTICLE_DOIS else set()
            allowed = own if page else allowed_all
            found = {m.group(0).rstrip(".,;:)\"'").lower() for m in re.finditer(r"\b10\.\d{4,9}/[^\s<>\"']+", text)}
            self.assertEqual(found - allowed, set(), f"{label} shows a DOI that is not ours or not registered: {sorted(found - allowed)}")
            # "DOI 10.84068" or "DOI: 10.xxxx" with no suffix is still a DOI shown as held.
            bare = re.findall(r"\bDOI\b(?:[\s:]|</?\w[^>]*>)*(?:is\s+)?(?:https?://\S*?)?10\.\d{4,9}\b(?!/)|doi\.org/10\.\d{4,9}\b(?!/)", text, re.I)
            self.assertEqual(bare, [], f"{label} shows a DOI prefix as a DOI: {bare}")
            if page and rel(page) not in REGISTERED_ARTICLE_DOIS:
                self.assertNotIn(CROSSREF_PREFIX, text, f"{label}: an unregistered article must not show our prefix at all")
        for f in ARTICLES:
            if rel(f) not in REGISTERED_ARTICLE_DOIS:
                self.assertNotIn(CROSSREF_PREFIX, norm(read(f)), f"{rel(f)} reference list must not carry our prefix")

    def test_doi_metadata_only_when_registered(self):
        keys = r"(citation_doi|bepress_citation_doi|prism\.doi|dc\.identifier|dcterms\.identifier)"
        for f in HTML_FILES:
            for name, content in parse(f).meta:
                if re.fullmatch(keys, name, re.I) and "10." in content:
                    self.assertIn(rel(f), REGISTERED_ARTICLE_DOIS, f"{rel(f)} {name} carries a DOI before registration")
                    self.assertEqual(norm(content).split("doi.org/")[-1].lower(), REGISTERED_ARTICLE_DOIS[rel(f)].lower())

    def test_unregistered_dois_are_stated(self):
        stated = r"\bDOIs?\b[^.;]{0,15}\bnot yet registered\b|\bnot yet have registered DOIs\b|\bNo journal-title or article DOI has been registered\b"
        names = ["about.html", "index.html", "llms.txt", "README.md"] + [rel(a) for a in ARTICLES]
        if not REGISTERED_ARTICLE_DOIS:
            for name in names:
                text = dict((l, t) for l, _, t in corpus())[name]
                self.assertRegex(text, "(?i)" + stated, f"{name} must say DOIs are not yet registered")
        for a in ARTICLES:
            if rel(a) not in REGISTERED_ARTICLE_DOIS:
                self.assertRegex(visible_text(a), r"DOI\s+not yet registered", f"{rel(a)} must say its DOI is not yet registered")

    def test_share_images_are_declared(self):
        import hashlib
        imgs = share_images()
        self.assertTrue(imgs, "no share image found")
        for img in imgs:
            self.assertTrue(os.path.exists(sidecar(img)), f"{rel(img)} needs {rel(sidecar(img))} listing every line of text in it")
            side = read(sidecar(img))
            m = re.search(r"^sha256: ([0-9a-f]{64})$", side, re.M)
            self.assertIsNotNone(m, f"{rel(sidecar(img))} must record the image hash")
            with open(img, "rb") as fh:
                digest = hashlib.sha256(fh.read()).hexdigest()
            self.assertEqual(digest, m.group(1), f"{rel(img)} changed: update {rel(sidecar(img))} to its text and hash")

    def test_share_image_says_no_more_than_its_sidecar(self):
        if not tool("tesseract"):
            self.skipTest("tesseract not installed")
        for img in share_images():
            words = set(re.findall(r"[a-z0-9]{3,}", norm(read(sidecar(img))).lower()))
            seen = re.findall(r"[a-z0-9]{3,}", norm(run("tesseract", img, "-", "--psm", "3")).lower())
            extra = sorted({w for w in seen if w not in words})
            self.assertEqual(extra, [], f"{rel(img)} shows words its sidecar does not declare: {extra}")

    def test_no_unprovable_claims(self):
        for label, _, text in corpus():
            for pat in self.BANNED_ALWAYS:
                self.assertIsNone(re.search(pat, text, re.I), f"{label} has unprovable claim /{pat}/")

    def test_active_membership_and_prefix_stated(self):
        self.assertTrue(CROSSREF_MEMBER)
        for name in ("index.html", "about.html", "README.md", "llms.txt"):
            self.assertIn(CROSSREF_PREFIX, read(os.path.join(ROOT, name)))

    def test_issn_only_when_assigned(self):
        for label, _, text in corpus():
            t = re.sub(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b", " ", text)     # ORCIDs are not ISSNs
            t = re.sub(r"\b(19|20)\d\d-(19|20)\d\d\b", " ", t)              # year ranges
            found = set(re.findall(r"\b\d{4}-?\d{3}[\dXx]\b(?=\W|$)", t))
            found = {x for x in found if "-" in x or re.search(r"ISSN\W{0,12}" + x, t, re.I)}
            if ISSN is None:
                self.assertEqual(found, set(), f"{label} shows an ISSN-like number before one is assigned: {sorted(found)}")
                self.assertIsNone(re.search(r"\b(e-?|p-?|print |online )?ISSN\b(?! not yet assigned)\W{0,12}\d", t, re.I), f"{label} shows an ISSN")
                self.assertIsNone(re.search(r"\"(e|p)?issn\"|name=\"(citation_issn|prism\.issn|prism\.eissn|dc\.source\.issn)\"", t, re.I), f"{label} carries ISSN metadata")
            else:
                self.assertEqual(found - {ISSN}, set(), f"{label} shows a number other than our ISSN: {sorted(found)}")
        if ISSN is None:
            for f in HTML_FILES:
                self.assertIn("ISSN not yet assigned", visible_text(f), f"{rel(f)} must state ISSN status")
            for _, pdf in article_pdfs():
                if tool("pdftotext"):
                    self.assertIn("ISSN not yet assigned", norm(run("pdftotext", pdf, "-")), f"{rel(pdf)} must state ISSN status")

    def test_review_status_stated_on_every_article(self):
        for f in ARTICLES:
            text = visible_text(f)
            self.assertRegex(text, r"Review( status)?:", f"{rel(f)} must state its review status")
            if re.search(r"Not yet peer reviewed|pending independent review", text, re.I):
                self.assertIn("Not yet peer reviewed", visible_text(os.path.join(ROOT, "editorial-policy.html")))


class TestPdfMatchesPage(unittest.TestCase):
    """The PDF is a landing-page asset; claim checks above already read it. These check it agrees."""

    def test_pdf_states_what_the_page_states(self):
        if not tool("pdftotext"):
            self.skipTest("pdftotext not installed")
        for page, pdf in article_pdfs():
            text = norm(run("pdftotext", pdf, "-"))
            self.assertIsNone(re.search(r"\bdoi:\s*10\.", text, re.I), f"{rel(pdf)} uses the doi: prefix")
            self.assertIn("Not yet peer reviewed", text, f"{rel(pdf)} must state review status like its page")
            for stale in (r"Pending independent review", r"Zenodo"):  # wording the page dropped
                self.assertIsNone(re.search(stale, text, re.I), f"{rel(pdf)} has stale wording /{stale}/")
            if rel(page) not in REGISTERED_ARTICLE_DOIS:
                self.assertRegex(text, r"Permalink & citation .{0,200}\bDOI not yet registered", f"{rel(pdf)} must say its DOI is not yet registered")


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
