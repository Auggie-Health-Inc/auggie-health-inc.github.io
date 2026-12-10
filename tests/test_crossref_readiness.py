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
import urllib.parse
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://auggie-health-inc.github.io"

# Flip these only when the fact is true (membership active, ISSN assigned).
CROSSREF_MEMBER = True
CROSSREF_PREFIX = "10.84068"
# Our DOIs, added only after the deposit is accepted and the DOI resolves, keyed by the page that
# shows them; that page and its PDF may show only these, plus third-party DOIs:
# {"articles/<slug>/index.html": ["10.84068/<suffix>", "10.84068/<suffix>.review1"]}
REGISTERED_ARTICLE_DOIS = {}
# The journal's own title-level DOI, once registered; any page may show it.
REGISTERED_JOURNAL_DOI = None  # e.g. "10.84068/augint"
ISSN = None  # e.g. "1234-5678" once assigned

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
        if tag == "meta" and (a.get("name") or a.get("property")):
            self.meta.append((a.get("name") or a.get("property"), a.get("content") or ""))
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
# Everything a reader, harvester or reviewer can be shown, as text fragments.
# Every file the site publishes is read (tests/ and scripts/ are code, not claims):
# visible text, every attribute (meta, alt, title, aria, external links), JSON-LD
# values, inline and linked CSS, text files line by line, each image's sidecar and
# OCR text, and each PDF's text, document info, XMP and link targets. A file type
# with no reader fails the suite, so nothing is skipped silently.
# ---------------------------------------------------------------------------

SLASHES = "∕⁄⧸╱／"
DASHES = "‐‑‒–—―−﹘﹣－"
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".avif", ".bmp", ".tif", ".tiff"}
MARKUP_EXT = {".html", ".htm", ".svg", ".xml"}
LINE_EXT = {".txt", ".md", ".cff", ".yml", ".yaml", ".bib", ".ris", ".csv", ".tsv", ""}
BLOCK_TAGS = set("""p li h1 h2 h3 h4 h5 h6 div section tr td th br dt dd dl header footer nav figcaption caption
    title article main aside blockquote pre table ul ol figure hr summary details label button option text
    tspan desc meta link""".split())


NOT_SHOWN_ATTRS = {"id", "class", "for", "rel", "lang", "dir", "width", "height", "loading", "decoding", "target",
                   "crossorigin", "integrity", "charset", "viewbox", "preserveaspectratio", "xmlns", "tabindex",
                   "d", "points", "transform", "x", "y", "x1", "x2", "y1", "y2", "cx", "cy", "r", "rx", "ry",
                   "fill", "stroke", "stroke-width", "font-size", "font-weight", "text-anchor", "dominant-baseline"}


def norm(t):
    t = unescape(t).replace("\\/", "/")
    t = urllib.parse.unquote(t)
    t = unicodedata.normalize("NFKC", t)
    t = "".join(c for c in t if unicodedata.category(c) != "Cf")   # zero-width and other invisible characters
    t = t.translate({ord(c): "/" for c in SLASHES})
    return t.translate({ord(c): "-" for c in DASHES})


def fragments(t, lines=False):
    """Split text into sentence-sized fragments."""
    t = norm(t)
    paras = t.split("\n") if lines else re.split(r"\n\s*\n", t)
    for para in paras:
        para = re.sub(r"\s+", " ", para).strip()
        for s in re.split(r"(?<=[.;!?])\s+|\s+[·|•]\s+", para):
            s = s.strip()
            if s:
                yield s


def json_pieces(o):
    """One fragment per JSON object (its scalar members together), so {"propertyID": "DOI",
    "value": "..."} reads as one statement."""
    out = []
    if isinstance(o, dict):
        out.append("; ".join(f"{k}: {v}" for k, v in o.items() if not isinstance(v, (dict, list))))
        for v in o.values():
            if isinstance(v, (dict, list)):
                out += json_pieces(v)
    elif isinstance(o, list):
        for v in o:
            out += json_pieces(v)
    else:
        out.append(str(o))
    return out


class Extract(html.parser.HTMLParser):
    """Visible text (block elements split it; inline tags such as <wbr> or <span> join it) plus
    every attribute and every script or style body. Comments are not published content."""

    def __init__(self, xml=False):
        super().__init__(convert_charrefs=True)
        self.xml, self.text, self.pieces, self.data_uris, self._raw = xml, [], [], [], None

    def handle_starttag(self, tag, attrs):
        if self.xml or tag in BLOCK_TAGS:
            self.text.append("\n\n")
        vals = []
        for k, v in attrs:
            if v is None:
                continue
            if v.strip().lower().startswith("data:"):
                self.data_uris.append(f"<{tag} {k}>")
            elif k in ("href", "src", "srcset", "poster", "action", "cite", "xlink:href") and not re.match(r"^\s*(\w+:|//)", v):
                continue  # a local path; the file it names is read on its own
            elif k in NOT_SHOWN_ATTRS:
                continue
            else:
                vals.append(f"{k}={v}")
        if vals:
            self.pieces.append(tag + " " + " ".join(vals))
        if tag in ("script", "style"):
            self._raw = (tag, dict(attrs).get("type") or "")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in ("script", "style"):
            self._raw = None

    def handle_endtag(self, tag):
        if self._raw and tag == self._raw[0]:
            self._raw = None
        if self.xml or tag in BLOCK_TAGS:
            self.text.append("\n\n")

    def handle_data(self, d):
        if not self._raw:
            self.text.append(d)
        elif "json" in self._raw[1]:
            try:
                self.pieces += json_pieces(json.loads(d))
            except ValueError:
                self.pieces.append(d)
        else:
            self.pieces += re.split(r"[;{}]", d)


def markup_fragments(src, xml=False):
    e = Extract(xml)
    e.feed(src)
    e.close()
    frags = list(fragments("".join(e.text)))
    for p in e.pieces:
        frags += list(fragments(p))
    return frags, e.data_uris


def published_files():
    """Every file GitHub Pages would serve from this checkout (tracked or new, not ignored)."""
    import subprocess
    try:
        out = subprocess.run(["git", "-C", ROOT, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                             capture_output=True, text=True, check=True).stdout.split("\0")
        files = [f for f in out if f and os.path.isfile(os.path.join(ROOT, f))]
    except (OSError, subprocess.CalledProcessError):
        files = [os.path.relpath(os.path.join(d, n), ROOT) for d, ds, ns in os.walk(ROOT)
                 if ".git" not in d.split(os.sep) for n in ns if n != ".DS_Store"]
    return sorted(os.path.join(ROOT, f) for f in files if not f.startswith(("tests/", "scripts/", ".git/")))


FILES = published_files()
HTML_FILES = [f for f in FILES if f.endswith(".html")]


def tool(name):
    import shutil
    return shutil.which(name)


def run(*cmd):
    import subprocess
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    return subprocess.run(list(cmd), capture_output=True, text=True, check=True, env=env, timeout=300).stdout


def sidecar(img):
    return os.path.splitext(img)[0] + ".txt"


def images():
    return [f for f in FILES if os.path.splitext(f)[1].lower() in IMAGE_EXT]


def sidecar_text(img):
    return re.sub(r"^(#.*|sha256:.*)$", "", read(sidecar(img)), flags=re.M)


def ocr(img):
    return run("tesseract", img, "-", "--psm", "3")


def ocr_hard(img):
    """Extra passes for small or dim text: thresholded both ways, enlarged, sparse-text mode.
    Noisier than ocr(), so only its claim words are checked."""
    try:
        from PIL import Image
    except ImportError:
        return ""
    import tempfile
    out = []
    g = Image.open(img).convert("L")
    g = g.resize((g.width * 2, g.height * 2))
    for cut in (lambda v: 0 if v > 45 else 255, lambda v: 0 if v < 210 else 255):
        with tempfile.NamedTemporaryFile(suffix=".png") as t:
            g.point(cut).save(t.name)
            out.append(run("tesseract", t.name, "-", "--psm", "11"))
    return "\n\n".join(out)


def pdf_hidden_text(path):
    """Document info, XMP and link targets, read from the raw and Flate-decoded streams
    with the standard library, so it runs where poppler is not installed."""
    import zlib
    with open(path, "rb") as fh:
        data = fh.read()
    blobs = [data]
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            blobs.append(zlib.decompress(m.group(1)))
        except zlib.error:
            pass
    out = []
    for b in blobs:
        for m in re.finditer(rb"<x:xmpmeta.*?</x:xmpmeta>", b, re.S):
            out.append(re.sub(r"<[^>]+>", "\n\n", m.group(0).decode("utf-8", "replace")))
        for m in re.finditer(rb"/(\w+)\s*\(((?:\\.|[^\\)])*)\)", b):
            key = m.group(1).decode("latin-1")
            if key in ("Registry", "Ordering", "FontFamily", "Lang"):  # font and language entries
                continue
            val = pdf_string(m.group(2))
            # Custom keys (/DOI, /ISSN, ...) keep their name, which is part of what they claim.
            out.append(val if key in ("URI", "Title", "Subject", "Keywords", "Author", "Creator", "Producer") else key + ": " + val)
    return "\n\n".join(out)


def pdf_string(b):
    """Decode a PDF literal string: \\ddd octal and \\n-style escapes; UTF-16 when it has a BOM."""
    esc = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f", b"(": b"(", b")": b")", b"\\": b"\\"}
    b = re.sub(rb"\\([0-7]{1,3}|.)", lambda m: bytes([int(m.group(1), 8) & 255]) if m.group(1)[:1].isdigit() else esc.get(m.group(1), m.group(1)), b, flags=re.S)
    return b[2:].decode("utf-16-be", "replace") if b.startswith(b"\xfe\xff") else b.decode("latin-1")


def article_pdfs():
    out = []
    for f in ARTICLES:
        for name, content in parse(f).meta:
            if name.lower() == "citation_pdf_url":
                out.append((f, local_target(content, f)))
    return out


_CORPUS = None


def corpus():
    """[(label, page_or_None, [fragments])] for every published file. page is the HTML page a
    PDF or page belongs to, so a page and its PDF may show only that page's registered DOIs."""
    global _CORPUS
    if _CORPUS is not None:
        return _CORPUS[0]
    pdf_page = {pdf: page for page, pdf in article_pdfs()}
    out, unreadable = [], []
    for f in FILES:
        ext = os.path.splitext(f)[1].lower()
        name = os.path.basename(f)
        if ext in MARKUP_EXT:
            frags, data_uris = markup_fragments(read(f), xml=(ext == ".xml"))
            unreadable += [f"{rel(f)} embeds {d}: save it as a file so it can be checked" for d in data_uris]
            out.append((rel(f), f if f.endswith(".html") else None, frags))
        elif ext in IMAGE_EXT:
            if tool("tesseract"):
                out.append((rel(f) + " (OCR)", None, list(fragments(ocr(f)))))
        elif f.endswith(".txt") and any(sidecar(i) == f for i in images()):
            out.append((rel(f), None, list(fragments(sidecar_text(next(i for i in images() if sidecar(i) == f)), lines=True))))
        elif ext in LINE_EXT or name in (".nojekyll", ".gitignore"):
            out.append((rel(f), None, list(fragments(read(f), lines=True))))
        elif ext == ".json":
            out.append((rel(f), None, [s for p in json_pieces(json.loads(read(f))) for s in fragments(p)]))
        elif ext == ".css":
            out.append((rel(f), None, [s for p in re.split(r"[;{}]", read(f)) for s in fragments(p)]))
        elif ext == ".pdf":
            page = pdf_page.get(f)
            if tool("pdftotext"):
                text = re.sub(r"\s+", " ", run("pdftotext", f, "-"))  # PDF line and paragraph breaks are layout, not meaning
                out.append((rel(f), page, list(fragments(text))))
            if tool("pdfinfo"):
                out.append((rel(f) + " (document info)", page, list(fragments(run("pdfinfo", f), lines=True))))
            out.append((rel(f) + " (metadata and links)", page, list(fragments(pdf_hidden_text(f)))))
        else:
            unreadable.append(f"{rel(f)}: no reader for this file type; add one to corpus() before publishing it")
    _CORPUS = (out, unreadable)
    return _CORPUS[0]


def unreadable_files():
    corpus()
    return _CORPUS[1]


def registered(page):
    """Our registered DOIs a page (or its PDF) may show."""
    v = REGISTERED_ARTICLE_DOIS.get(rel(page)) if page else None
    own = {d.lower() for d in ([v] if isinstance(v, str) else (v or []))}
    return own | ({REGISTERED_JOURNAL_DOI.lower()} if REGISTERED_JOURNAL_DOI else set())


def corpus_text():
    """{label: text} with fragments joined; " | " keeps the fragment boundaries visible to checks."""
    return {label: " | ".join(frags) for label, _, frags in corpus()}


# A fragment that mentions any of these is a claim about the journal's standing, and must match a
# line in tests/approved_claims.txt that a person has checked is true. New wording, a new indexer
# name or a new spelling of an old claim therefore fails until someone approves it.
CLAIM_TERMS = re.compile(r"""(?<![a-z])(
    dois? | digital\ object\ identifiers? | 10\.\d{2,9} | crossref | crossmark | similarity\ check | ithenticate |
    cited[\s-]by | e?-?issns? | p-?issn | issn-l | index(ed|es|ing|er|ers)? | abstract(ed|ing)\ (in|by|and) |
    (listed|included|covered|discoverable|found|available)\ (in|by|on|with|through)\ (\w+\ ){0,3}(database|index|directory|catalog\w*|library|libraries|service|platform)s? |
    discoverable | archiv\w* | preserv(ed|ation) | deposit\w* | lockss | clockss | portico | wayback | zenodo |
    figshare | software\ heritage | members?(hip)? | sponsor\w* | accredit\w* | certif\w* | endors\w* |
    cope | committee\ on\ publication\ ethics | oaspa | open\ access\ scholarly | doaj | directory\ of\ open\ access |
    scopus | pubmed | pmc | medline | embase | ebsco | proquest | clarivate | web\ of\ science | google\ scholar |
    openalex | semantic\ scholar | dimensions | scilit | ulrich\w* | impact\ factor | citescore | jcr | sjr |
    peer[\s-]?review\w* | refereed | regist\w* | permanent\w* | persistent\w* | citable | perpetual\w* |
    long[\s-]term | prefix\w*
)(?![a-z])""", re.X)
OWN_LINKS = re.compile(r"https?://auggie-health-inc\.github\.io\S*|(?<![\w/])[\w./-]+\.(?:html?|xml|txt|pdf|png|jpe?g|gif|webp|svg|css|md|cff|json)\b", re.I)


def is_claim(fragment):
    t = OWN_LINKS.sub(" ", fragment.lower())
    return bool(CLAIM_TERMS.search(t) or CLAIM_TERMS.search(re.sub(r"-\s+", "", t)))


def claim_key(fragment):
    return re.sub(r"[^0-9a-z]+", "", norm(fragment).casefold())


LEDGER = os.path.join(ROOT, "tests", "approved_claims.txt")


def approved_claims():
    lines = [l.strip() for l in read(LEDGER).splitlines()]
    return {claim_key(l): l for l in lines if l and not l.startswith("#")}


NEGATION_BEFORE = re.compile(r"\b(not|no|never|until|unless|once|before|yet to|without|planned|will|if|can|may|could|would|eligible)\b", re.I)
NEGATION_AFTER = re.compile(r"^[^.;|]{0,40}\b(not yet|once|until|after|when|planned|later)\b", re.I)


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
    # Never true for this journal today; each needs evidence before it may appear.
    BANNED_ALWAYS = [
        # Wording from earlier drafts that overstated the journal. Claims about DOIs, indexing,
        # archiving, membership and review are gated by tests/approved_claims.txt instead.
        r"(?<![a-z])[ep]?-?ISSN\W{0,4}(pending|applied|application|requested|reserved|in process)\b",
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
        for label, text in corpus_text().items():
            for pat in self.BANNED_UNTIL_MEMBER:
                self.assertEqual(affirmative(pat, text), [], f"{label} claims Crossref status: /{pat}/")

    def test_membership_not_described_as_pending(self):
        if not CROSSREF_MEMBER:
            self.skipTest("membership not active")
        for label, text in corpus_text().items():
            for pat in self.STALE_MEMBERSHIP:
                self.assertIsNone(re.search(pat, text, re.I), f"{label} still describes Crossref membership as pending: /{pat}/")

    def test_registered_dois_are_ours(self):
        if REGISTERED_JOURNAL_DOI:
            self.assertRegex(REGISTERED_JOURNAL_DOI, "^" + re.escape(CROSSREF_PREFIX) + r"/\S+$", "REGISTERED_JOURNAL_DOI is not under our prefix")
        for page, dois in REGISTERED_ARTICLE_DOIS.items():
            self.assertTrue(os.path.exists(os.path.join(ROOT, page)), f"REGISTERED_ARTICLE_DOIS names a page that does not exist: {page}")
            for d in registered(os.path.join(ROOT, page)):
                self.assertRegex(d, "^" + re.escape(CROSSREF_PREFIX) + r"/\S+$", f"{d} is not a DOI under our prefix")

    def test_only_registered_dois_appear(self):
        # A DOI under our prefix must be registered, and a page (or its PDF) may show only its own.
        # Third-party DOIs (references, data deposits) are other publishers' and may appear.
        everywhere = set().union(registered(None), *[registered(os.path.join(ROOT, p)) for p in REGISTERED_ARTICLE_DOIS])
        ours = re.escape(CROSSREF_PREFIX) + r"/[^\s<>\"'|]+"
        for label, page, frags in corpus():
            text = " | ".join(frags)
            allowed = registered(page) if page and rel(page).startswith("articles" + os.sep) else everywhere
            found = {m.group(0).rstrip(".,;:)]\"'").lower() for m in re.finditer(ours, text, re.I)}
            self.assertEqual(found - allowed, set(), f"{label} shows a DOI under our prefix that is not registered for it: {sorted(found - allowed)}")
            if page in ARTICLES and not (registered(page) - registered(None)):
                self.assertNotIn(CROSSREF_PREFIX, text, f"{label}: an article with no registered DOI must not show our prefix at all")

    def test_doi_metadata_only_when_registered(self):
        keys = r"(citation_doi|bepress_citation_doi|prism\.doi|dc\.identifier|dcterms\.identifier|og:doi)"
        for f in HTML_FILES:
            for name, content in parse(f).meta:
                if re.fullmatch(keys, name, re.I) and "10." in norm(content):
                    doi = norm(content).strip().split("doi.org/")[-1].lower()
                    self.assertIn(doi, registered(f), f"{rel(f)} {name} carries a DOI that is not registered for this page: {content}")

    def test_doi_status_statements_match_registration(self):
        stated = r"\bDOIs?\b[^.;|]{0,15}\bnot yet registered\b|\bnot yet have registered DOIs\b|\bNo journal-title or article DOI has been registered\b"
        texts = corpus_text()
        if not REGISTERED_ARTICLE_DOIS and not REGISTERED_JOURNAL_DOI:
            for name in ["about.html", "index.html", "llms.txt", "README.md"] + [rel(a) for a in ARTICLES]:
                self.assertRegex(texts[name], "(?i)" + stated, f"{name} must say DOIs are not yet registered")
        else:
            stale = [r"\bNo journal-title or article DOI has been registered\b", r"\bnot yet have registered DOIs\b"]
            if REGISTERED_ARTICLE_DOIS:  # with only the journal DOI registered, these stay true
                stale += [r"\bindividual DOIs are not yet registered\b", r"\bNone are registered yet\b"]
            for label, text in texts.items():
                self.assertNotRegex(text, "(?i)" + "|".join(stale), f"{label} still says no DOI is registered")
        for a in ARTICLES:
            if registered(a) - registered(None):
                self.assertNotRegex(visible_text(a), r"DOI\s+not yet registered|until its DOI is registered", f"{rel(a)} still says its DOI is not yet registered")
            else:
                self.assertRegex(visible_text(a), r"DOI\s+not yet registered", f"{rel(a)} must say its DOI is not yet registered")

    def test_images_are_declared(self):
        import hashlib
        for img in images():
            self.assertTrue(os.path.exists(sidecar(img)), f"{rel(img)} needs {rel(sidecar(img))} listing every line of text in it")
            side = read(sidecar(img))
            m = re.search(r"^sha256: ([0-9a-f]{64})$", side, re.M)
            self.assertIsNotNone(m, f"{rel(sidecar(img))} must record the image hash")
            with open(img, "rb") as fh:
                digest = hashlib.sha256(fh.read()).hexdigest()
            self.assertEqual(digest, m.group(1), f"{rel(img)} changed: update {rel(sidecar(img))} to its text and hash")

    def test_image_says_no_more_than_its_sidecar(self):
        # Every word in the image must be in the sidecar, and every passage that makes a claim
        # must read exactly as a sidecar line (whose wording the claims ledger then checks).
        if not tool("tesseract"):
            self.skipTest("tesseract not installed")
        words = lambda s: tuple(re.findall(r"[a-z0-9]+", norm(s).lower()))
        for img in images():
            if not os.path.exists(sidecar(img)):
                continue  # test_images_are_declared reports it
            side = sidecar_text(img)
            declared = set(words(side))
            lines = {words(l) for l in side.splitlines()}
            for para in re.split(r"\n\s*\n", ocr(img)):
                seen = words(para)
                extra = sorted({w for w in seen if len(w) >= 3 and w not in declared})
                self.assertEqual(extra, [], f"{rel(img)} shows words its sidecar does not declare: {extra}")
                if is_claim(" ".join(seen)):
                    self.assertIn(seen, lines, f"{rel(img)} shows {' '.join(seen)!r}; its sidecar must have that exact line")
            for m in CLAIM_TERMS.finditer(norm(ocr_hard(img))):
                missing = [w for w in words(m.group(0)) if w not in declared]
                self.assertEqual(missing, [], f"{rel(img)} has small or faint text {m.group(0)!r} its sidecar does not declare")

    def test_no_unprovable_claims(self):
        for label, text in corpus_text().items():
            for pat in self.BANNED_ALWAYS:
                self.assertEqual(affirmative(pat, text), [], f"{label} has unprovable claim /{pat}/")

    def test_active_membership_and_prefix_stated(self):
        self.assertTrue(CROSSREF_MEMBER)
        for name in ("index.html", "about.html", "README.md", "llms.txt"):
            self.assertIn(CROSSREF_PREFIX, read(os.path.join(ROOT, name)))

    def test_issn_only_when_assigned(self):
        def valid_issn(x):
            d = x.replace("-", "").upper()
            total = sum(int(c) * w for c, w in zip(d[:7], range(8, 1, -1)))
            check = (11 - total % 11) % 11
            return d[7] == ("X" if check == 10 else str(check))
        for label, text in corpus_text().items():
            t = re.sub(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b", " ", text)     # ORCIDs are not ISSNs
            t = re.sub(r"\b10\.\d{4,9}/[^\s|]+", " ", t)                       # nor are DOI suffixes
            nums = set(re.findall(r"\b\d{4}-?\d{3}[\dXx]\b(?=\W|$)", t))
            # A checksum-valid NNNN-NNNN anywhere, or any eight digits near the word ISSN.
            found = {x for x in nums if ("-" in x and valid_issn(x)) or re.search(r"ISSN.{0,30}?" + x, t, re.I)}
            if ISSN is None:
                self.assertEqual(found, set(), f"{label} shows an ISSN-like number before one is assigned: {sorted(found)}")
                self.assertIsNone(re.search(r"(?<![a-z])[ep]?-?ISSN(-L)?\b(?! not yet assigned)\W{0,12}\d", t, re.I), f"{label} shows an ISSN")
                self.assertIsNone(re.search(r"(?<![a-z])[\w.]*[ep]?-?issn(-l)?\s*[:=]\s*[\"']?\d|(name|property)=\S*issn\b", t, re.I), f"{label} carries ISSN metadata")
            else:
                self.assertEqual(found - {ISSN}, set(), f"{label} shows a number other than our ISSN: {sorted(found)}")
                self.assertNotIn("ISSN not yet assigned", text, f"{label} still says no ISSN is assigned")
        if ISSN is None:
            for f in HTML_FILES:
                self.assertIn("ISSN not yet assigned", visible_text(f), f"{rel(f)} must state ISSN status")
            for _, pdf in article_pdfs():
                if tool("pdftotext"):
                    self.assertIn("ISSN not yet assigned", norm(run("pdftotext", pdf, "-")), f"{rel(pdf)} must state ISSN status")

    def test_only_our_prefix_appears_bare(self):
        # A DOI prefix on its own (no "/suffix") can only be ours; any other is a typo or a false claim.
        for label, text in corpus_text().items():
            bare = set(re.findall(r"(?<![\d.])10\.\d{4,9}(?![\d/])", text)) - {CROSSREF_PREFIX}
            self.assertEqual(bare, set(), f"{label} shows a DOI prefix that is not ours: {sorted(bare)}")

    def test_review_status_stated_on_every_article(self):
        for f in ARTICLES:
            text = visible_text(f)
            self.assertRegex(text, r"Review( status)?:", f"{rel(f)} must state its review status")
            if re.search(r"Not yet peer reviewed|pending independent review", text, re.I):
                self.assertIn("Not yet peer reviewed", visible_text(os.path.join(ROOT, "editorial-policy.html")))


class TestClaimsLedger(unittest.TestCase):
    """Fail closed: any sentence about DOIs, Crossref, ISSN, indexing, archiving, membership,
    endorsements or peer review must match a line in tests/approved_claims.txt that a person has
    checked is true. A new false claim fails however it is worded, until someone approves it."""

    def test_every_file_has_a_reader(self):
        self.assertEqual(unreadable_files(), [], "published files the checks cannot read")

    def test_every_claim_is_approved(self):
        ok = approved_claims()
        missing = []
        for label, _, frags in corpus():
            if label.endswith("(OCR)"):
                continue  # OCR must match the sidecar exactly (see test_image_says_no_more_than_its_sidecar)
            for s in frags:
                if is_claim(s) and claim_key(s) not in ok:
                    missing.append(f"{label}: {s}")
        self.assertEqual(missing, [], "claims not in tests/approved_claims.txt. Add a line only after checking it is true.")

    def test_no_stale_approvals(self):
        # Every approved line still appears somewhere, so the ledger stays a list of what the site says.
        if not all(tool(t) for t in ("pdftotext", "pdfinfo")):
            self.skipTest("pdftotext/pdfinfo not installed; PDF text not read")
        used = {claim_key(s) for label, _, frags in corpus() for s in frags}
        stale = sorted(line for key, line in approved_claims().items() if key not in used)
        self.assertEqual(stale, [], "approved lines no longer on the site; remove them from tests/approved_claims.txt")


class TestPdfMatchesPage(unittest.TestCase):
    """The PDF is a landing-page asset; claim checks above already read it. These check it agrees."""

    def test_pdf_states_what_the_page_states(self):
        if not tool("pdftotext"):
            self.skipTest("pdftotext not installed")
        for page, pdf in article_pdfs():
            text = re.sub(r"\s+", " ", norm(run("pdftotext", pdf, "-")))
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
