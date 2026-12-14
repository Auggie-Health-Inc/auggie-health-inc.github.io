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
JOURNAL_DOI = "10.84068/augintell"
INAUGURAL_PATH = "articles/deterministic-clinical-simulation-llm-narration/index.html"
REGISTERED_ARTICLE_DOIS = {INAUGURAL_PATH: "10.84068/augintell.2026.001"}
# The journal's own title-level DOI, once registered; any page may show it.
REGISTERED_JOURNAL_DOI = JOURNAL_DOI
ISSN = None  # e.g. "1234-5678" once assigned
# People shown as editors or board members, each added only after they agreed in writing to serve,
# with their ORCID iD. A board card, a JSON-LD editor or an ORCID for anyone else fails.
MASTHEAD = {"Pulkit Singhal": "0009-0009-4335-6035", "Parul Jindal": "0009-0002-2308-0456"}
# Authors and reviewers who agreed in writing to be named, with their ORCID iD (or None).
# They may appear in bylines, review pages and as JSON-LD author/reviewedBy on articles,
# but never on a board or editor card or as a JSON-LD editor.
CONTRIBUTORS = {}
# A specialty or job field the owner confirmed for a MASTHEAD person, in their words, e.g.
# {"Pulkit Singhal": "neurology"}. Until a person is listed here, nothing on the site may give them one.
MASTHEAD_SPECIALTIES = {}
# JSON-LD roles that say someone handled or vouches for the journal; MASTHEAD people only.
EDITOR_ROLES = {"editor", "accountablePerson", "publisher", "sponsor", "funder", "copyrightHolder", "provider"}
# Hosts the site may load fonts from; any other remote image, script, frame or stylesheet fails,
# because the checks cannot read what it shows.
REMOTE_HOSTS_ALLOWED = {"fonts.googleapis.com", "fonts.gstatic.com"}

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
MARKUP_EXT = {".html", ".htm", ".xml"}
LINE_EXT = {".txt", ".md", ".cff", ".yml", ".yaml", ".bib", ".ris", ".csv", ".tsv", ""}
BLOCK_TAGS = set("""p li h1 h2 h3 h4 h5 h6 div section tr td th br dt dd dl header footer nav figcaption caption
    title article main aside blockquote pre table ul ol figure hr summary details label button option text
    desc meta link""".split())  # <tspan> is inline: design tools split one word into several


NOT_SHOWN_ATTRS = {"id", "class", "for", "rel", "lang", "dir", "width", "height", "loading", "decoding", "target",
                   "crossorigin", "integrity", "charset", "viewbox", "preserveaspectratio", "xmlns", "tabindex",
                   "d", "points", "transform", "x", "y", "x1", "x2", "y1", "y2", "cx", "cy", "r", "rx", "ry",
                   "fill", "stroke", "stroke-width", "font-size", "font-weight", "text-anchor", "dominant-baseline"}


DATA_URI = re.compile(r"(?i)(?<![\w-])data:\s*([a-z]+/[\w.+-]+|[;,])")
RESOURCE_ATTRS = {"src", "srcset", "poster", "data", "href", "xlink:href", "background"}
RESOURCE_TAGS = {"img", "iframe", "script", "embed", "object", "video", "audio", "source", "track", "image",
                 "use", "input", "frame", "portal", "picture"}


def remote_resources(raw):
    """Remote URLs a page or stylesheet loads (not plain links), outside REMOTE_HOSTS_ALLOWED."""
    urls = []
    class P(html.parser.HTMLParser):
        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            rel_ = (a.get("rel") or "").lower()
            loads = tag in RESOURCE_TAGS or (tag == "link" and re.search(r"stylesheet|icon|preload|prefetch|manifest|import", rel_))
            for k, v in attrs:
                if v and (k in RESOURCE_ATTRS and loads or k == "style"):
                    urls.extend(re.findall(r"(?:https?:)?//[^\s,'\")]+", v))
    P().feed(raw)
    urls += re.findall(r"(?:url\(\s*['\"]?|@import\s+['\"])((?:https?:)?//[^'\")\s]+)", raw)
    return [u for u in urls if urllib.parse.urlsplit(u if "://" in u else "https:" + u).hostname not in REMOTE_HOSTS_ALLOWED]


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
        for s in re.split(r"(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)(?<!\bProf\.)(?<!\bInc\.)(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\betc\.)(?<!\bLtd\.)(?<!\bCo\.)(?<!\bU\.S\.)(?<!\bet al\.)(?<=[.;!?])\s+|\s+[·|•]\s+", para):
            s = s.strip()
            if s:
                yield s


def js_fragments(src):
    """Text a script can put on a page: its string literals and comments. A literal that is a single
    lower-case token (a selector, MIME type, option name) is code, not wording, unless it is a claim term."""
    out = []
    for m in re.finditer(r"//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`", src, re.S):
        t = m.group(0)
        if t.startswith(("//", "/*")):
            t = re.sub(r"^\s*(//|/\*+|\*/?)", " ", t.strip("/*"), flags=re.M)
        else:
            t = re.sub(r"\$\{[^}]*\}", " ", t[1:-1])
        t = t.strip()
        if not re.search(r"[A-Za-z]", t):
            continue
        if re.search(r"\s", t) or re.match(r"[A-Z][a-z]", t) or is_claim(t):
            out.extend(fragments(t))
    return out


def json_people(o, role=None):
    """(role, name) for every Person; role is the key that points at it ("author", "editor")."""
    if isinstance(o, dict):
        if o.get("@type") == "Person" and o.get("name"):
            yield role, o["name"]
        for k, v in o.items():
            yield from json_people(v, k)
    elif isinstance(o, list):
        for v in o:
            yield from json_people(v, role)


def text_fragments(t):
    """Prose files: a hard-wrapped sentence is read whole; list items, headings, quotes and table
    rows stay separate."""
    t = re.sub(r"\n(?=[ \t]*(?:[-*+>|#]|\d+[.)]\s|\[\d+\]))", "\n\n", norm(t))
    return fragments(re.sub(r"(?m)^([ \t]*#.*)$", "\\1\n", t))


def json_roles(o, role=None):
    """(key, name) for every named object (Person or Organization) and the key that points at it."""
    if isinstance(o, dict):
        if role and isinstance(o.get("name"), str):
            yield role, o["name"]
        for k, v in o.items():
            yield from json_roles(v, k)
    elif isinstance(o, list):
        for v in o:
            yield from json_roles(v, role)


def json_pieces(o, role=None):
    """One fragment per JSON object (its scalar members together), so {"propertyID": "DOI",
    "value": "..."} reads as one statement. A nested object is led by the key that points at it
    ("editor: @type: Person, name: ..."), so the role is part of what gets approved."""
    out = []
    lead = f"{role}: " if role else ""
    if isinstance(o, dict):
        flat = lambda v: not isinstance(v, (dict, list)) or (isinstance(v, list) and all(not isinstance(x, (dict, list)) for x in v))
        out.append(lead + ", ".join(f"{k}: {', '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in o.items() if flat(v)))
        for k, v in o.items():
            if not flat(v):
                out += json_pieces(v, k)
    elif isinstance(o, list):
        for v in o:
            out += json_pieces(v, role)
    else:
        out.append(lead + str(o))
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
            if v.strip().lower().startswith("data:") or DATA_URI.search(v):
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

    def unknown_decl(self, data):
        if data.upper().startswith("CDATA["):   # feeds and inline SVG show CDATA text
            self.handle_data(data[6:])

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
        files = [f for f in out if f and os.path.isfile(os.path.join(ROOT, f)) and os.path.basename(f) != ".DS_Store"]
    except (OSError, subprocess.CalledProcessError):
        files = [os.path.relpath(os.path.join(d, n), ROOT) for d, ds, ns in os.walk(ROOT)
                 if ".git" not in d.split(os.sep) for n in ns if n != ".DS_Store"]
    # GitHub Pages serves tests/ and scripts/ too; only the checks, the ledger and build code are skipped.
    skip = lambda f: f in SKIPPED or f.startswith(".git/") or (f.startswith(("scripts/", "tests/")) and f.endswith((".py", ".sh")))
    return sorted(os.path.join(ROOT, f) for f in files if not skip(f))


SKIPPED = {"tests/test_crossref_readiness.py", "tests/approved_claims.txt"}


FILES = published_files()
HTML_FILES = [f for f in FILES if f.endswith(".html")]


# Missing PDF or OCR readers fail the run: a check that cannot read a file must not pass it.
READERS_OPTIONAL = os.environ.get("ALLOW_MISSING_READERS") == "1"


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


def pillow():
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


def frames(img):
    try:
        from PIL import Image
        with Image.open(img) as im:
            return getattr(im, "n_frames", 1)
    except Exception:
        return 1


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
    blobs = [re.sub(rb"stream\r?\n.*?\r?\nendstream", b"", data, flags=re.S)]   # stream bodies are read below, decoded
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        head = data[max(0, m.start() - 400):m.start()].rsplit(b" obj", 1)[-1]
        if re.search(rb"/Length[123]\b|/Subtype\s*/(Image|Type1C|CIDFontType0C|OpenType)\b", head):
            continue   # font programs and images: binary, not text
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
        for m in re.finditer(rb"/(\w+)\s*<([0-9A-Fa-f\s]+)>", b):
            key = m.group(1).decode("latin-1")
            if key in ("Registry", "Ordering", "FontFamily", "Lang", "ID", "O", "U", "OE", "UE", "Perms"):
                continue
            raw = bytes.fromhex(re.sub(rb"\s", b"", m.group(2)).decode().ljust(2, "0")) if m.group(2).strip() else b""
            val = raw[2:].decode("utf-16-be", "replace") if raw.startswith(b"\xfe\xff") else raw.decode("latin-1")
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
        if ext not in IMAGE_EXT and ext != ".pdf":
            try:
                read(f)
            except UnicodeDecodeError:
                unreadable.append(f"{rel(f)} is not UTF-8 text; remove it or add a reader for it")
                continue
        if ext in (".html", ".htm", ".css", ".xml", ".svg"):
            raw = read(f)
            if DATA_URI.search(raw):
                unreadable.append(f"{rel(f)} embeds a data: URI: save it as a file so it can be checked")
            unreadable += [f"{rel(f)} loads {u}, which the checks cannot read: host it here (images with a sidecar)" for u in remote_resources(raw)]
        if ext == ".svg":
            unreadable.append(f"{rel(f)}: SVG can hold outlined or path text the checks cannot read; publish a PNG with a sidecar instead")
        elif ext in MARKUP_EXT:
            frags, data_uris = markup_fragments(read(f), xml=(ext == ".xml"))
            unreadable += [f"{rel(f)} embeds {d}: save it as a file so it can be checked" for d in data_uris]
            out.append((rel(f), f if f.endswith(".html") else None, frags))
        elif ext in IMAGE_EXT:
            if not pillow() and not READERS_OPTIONAL:
                unreadable.append(f"{rel(f)}: Pillow is not installed, so frames and faint text were not read (pip install Pillow, or set ALLOW_MISSING_READERS=1 for a partial run)")
            if frames(f) > 1:
                unreadable.append(f"{rel(f)} is animated; only one frame can be read, so publish each frame as its own image")
            if not tool("tesseract") and not READERS_OPTIONAL:
                unreadable.append(f"{rel(f)}: tesseract is not installed, so its text was not read (install it, or set ALLOW_MISSING_READERS=1 for a partial run)")
            if tool("tesseract"):
                out.append((rel(f) + " (OCR)", None, list(fragments(ocr(f)))))
        elif f.endswith(".txt") and any(sidecar(i) == f for i in images()):
            out.append((rel(f), None, list(fragments(read(f), lines=True))))  # comments in it are published too
        elif ext in (".txt", ".md"):
            out.append((rel(f), None, list(text_fragments(read(f)))))
        elif ext in LINE_EXT or name in (".nojekyll", ".gitignore"):
            out.append((rel(f), None, list(fragments(read(f), lines=True))))
        elif ext == ".json":
            out.append((rel(f), None, [s for p in json_pieces(json.loads(read(f))) for s in fragments(p)]))
        elif ext == ".css":
            out.append((rel(f), None, [s for p in re.split(r"[;{}]", read(f)) for s in fragments(p)]))
        elif ext in (".js", ".mjs"):
            out.append((rel(f), None, js_fragments(read(f))))
        elif ext == ".pdf":
            page = pdf_page.get(f)
            for t in ("pdftotext", "pdfinfo"):
                if not tool(t) and not READERS_OPTIONAL:
                    unreadable.append(f"{rel(f)}: {t} (poppler) is not installed, so it was not read (install it, or set ALLOW_MISSING_READERS=1 for a partial run)")
            if tool("pdftotext"):
                text = re.sub(r"\s+", " ", run("pdftotext", f, "-"))  # PDF line and paragraph breaks are layout, not meaning
                text = rejoin_dois(text)
                out.append((rel(f), page, list(fragments(text))))
            if tool("pdfinfo"):
                info = run("pdfinfo", f)
                try:
                    info += "\n" + run("pdfinfo", "-custom", f)   # custom keys such as /DOI or /ISSN
                except Exception:
                    pass
                info = "\n".join(l for l in info.splitlines() if not re.match(r"(File size|Producer|CreationDate|ModDate|Pages|Page size|Page rot|PDF version|Optimized|Tagged|UserProperties|Suspects|Form|JavaScript|Encrypted|Metadata Stream|Custom Metadata):", l))
                out.append((rel(f) + " (document info)", page, list(fragments(info, lines=True))))
            out.append((rel(f) + " (metadata and links)", page, list(fragments(pdf_hidden_text(f)))))
        else:
            unreadable.append(f"{rel(f)}: no reader for this file type; add one to corpus() before publishing it")
    _CORPUS = (out, unreadable)
    return _CORPUS[0]


# Wording that describes a DOI as still to come; wrong once it is registered.
STALE_DOI_STATUS = r"(?i)\bDOI\s+(not yet registered|planned|pending)\b|\bregistration\W{0,3}\s*(is\s+)?(planned|not yet completed|pending)\b|\buntil (its DOI is registered|registration is complete)\b"


def rejoin_dois(text):
    """A DOI that a PDF wrapped across lines comes back with a space in it, or, when the wrap fell
    on one of its hyphens, without that hyphen; put each DOI we know of (registered, or a link
    target in the PDF) back together."""
    known = set(registered(None))
    for v in REGISTERED_ARTICLE_DOIS.values():
        known |= {d.lower() for d in ([v] if isinstance(v, str) else v)}
    for d in sorted(known, key=len, reverse=True):
        text = re.sub(r"\s?".join(re.escape(c) + ("?" if c == "-" else "") for c in d), d, text, flags=re.I)
    return text


def unreadable_files():
    corpus()
    return _CORPUS[1]


def registered(page):
    """Our registered DOIs a page (or its PDF) may show."""
    v = REGISTERED_ARTICLE_DOIS.get(rel(page).replace(os.sep, "/")) if page else None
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
    long[\s-]term | prefix\w* |
    reviewed | reviews?\ by | reviewers? | vetted | vetting | refereeing | (approved|recogni[sz]ed|accepted|trusted|verified)\ by |
    icmje | wame | stm | alpsp | national\ library | library\ of\ congress | nlm | ror |
    referees? | (double|single|triple)[\s-]?blind\w* | blind(ed)?\ review | handling\ editors? | editorial\ board | board\ members? |
    cinahl | psycinfo | psycarticles | wos | eric | latindex | sherpa | romeo | erih | inspec | compendex | biosis | cabi |
    jif | journal\ citation\ reports? | scimago | quartile | rank(ed|ing|ings)? | h-index | plan\ s | dora | signator\w* | complian\w* |
    resolvable | identifiers? | d\.\s?o\.\s?i\.? | cross\ ref |
    official\ (journal|publication|organ) | supported\ by | partner\w* | recommended\ by | affiliat\w* | funded\ by |
    backed\ by | on\ behalf\ of | in\ (association|collaboration|cooperation)\ with | universit(y|ies) | institutes?\ of |
    school\ of | college\ of | association | society | foundation | academy | nih | nsf |
    perpetu\w* | arctic | vault | safeguard\w* | forever | (held|stored|kept|hosted|mirrored|copied)\ (by|in|at|with) |
    serial\ numbers? | international\ standard
)(?![a-z])""", re.X)
OWN_LINKS = re.compile(r"https?://auggie-health-inc\.github\.io\S*|(?<![\w/:.@%-])(?:\.{0,2}/)?(?:[\w-]+/)*[\w-]+\.(?:html?|xml|txt|pdf|png|jpe?g|gif|webp|svg|css|md|cff|json)\b", re.I)


def is_claim(fragment):
    t = OWN_LINKS.sub(" ", fragment.lower())
    return bool(CLAIM_TERMS.search(t) or CLAIM_TERMS.search(re.sub(r"-\s+", "", t)))


def is_prose(fragment):
    """Two or more words: a phrase that can say something about the journal."""
    return len(re.findall(r"[A-Za-z]{2,}", OWN_LINKS.sub(" ", norm(fragment)))) >= 2


# In an article body, a sentence about the journal or about how this article was handled is the
# journal's wording and needs approval; research prose (methods, data deposits, ethics board,
# databases searched, reference titles) does not.
SELF_REFERENCE = re.compile(r"(?i)\b(this|our|the) (journal|article|paper|manuscript|submission|publication|preprint)\b|\b(this|our) (document|page|text|write-?up|description|overview)\b|augmented intelligence|\bbefore publication\b|\bpublished (here|in this)\b|\b(handling )?editors?\b|\breview (status|record)\b")
BODY_TERMS = re.compile(r"(?i)\bcrossref\b|\bissn\b|peer[\s-]?review|impact factor|\bindexed in\b|\brefere(es?|ed|eing)\b|editorial board|"
                        r"accepted for publication|\bacceptance\b|\baccepted (on )?(\d|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d)|expert[\s-]?(reviewed|checked|vetted|validated|approved)|"
                        r"independent(ly)? review|external(ly)? review|\breviewers?\b|\breferees?\b|\bvalidated by\b|"
                        r"editorial (staff|team|office|handling)|careful handling|handling (team|editor)|"
                        r"\b(open|blind\w*|double[\s-]blind\w*|single[\s-]blind\w*) review|blind[\s-]reviewed|rounds? of (review|revision)|"
                        r"\bevaluators?\b|anonymous (experts?|readers?|assessors?)|(revised|accepted) after\b|"
                        r"\b(expert|editorial|editor\w*|formal|statistical|methodolog\w*|scientific|internal|external|independent)\s+(review|assessment|scrutiny|critique)\b|"
                        r"\bduring (the )?review\b|\b(approved|cleared) for publication\b|\b(prior to|ahead of) publication\b|\bindexed (by|on)\b|"
                        r"\bbefore (it|this \w+) (was|is|were) (posted|published|released)\b|\bbefore (it )?appear\w* (online|here)\b")
# "This work was externally assessed", "our report was critiqued": a handling verb about this piece of work.
SELF_HANDLED = re.compile(r"(?i)\b(this|our|the present)\s+(?:[\w-]+\s+){0,2}?(work|study|report|article|paper|commentary|analysis|manuscript|submission|preprint|version|piece|verdict|note|brief|essay|editorial|letter|issue|volume|series|venue|contribution|document|page|text|write-?up|description|overview)\b"
                          r"[^.;|]{0,60}\b(review\w*|assess\w*|critiqu\w*|vetted|scrutini[sz]\w*|appeared (online|here)|posted)\b")
# Any mention of review, critique or a draft in research text (not the reference list) needs a ledger
# line: "Two neurologists reviewed the draft" reads as a review claim however it is worded, and the
# honest uses (a systematic review, the institutional review board) cost one approval each.
REVIEW_WORD = re.compile(r"(?i)\b(review(s|ed|ing|ers?)?|critiqu\w*|drafts?)\b")
# "DOI" in body text, once DOI links and DOI numbers (data citations, references) are taken out.
BODY_DOI = lambda t: re.search(r"(?i)\bDOIs?\b|\bdigital object identifiers?\b", re.sub(r"(?i)(https?://\s*)?(dx\.)?doi\.org/\S+|\bdoi\s*:?\s*10\.\d{4,9}/\S+|\b10\.\d{4,9}/\S+", "", t))
# A sentence whose subject is this piece of work ("this commentary", "our report") and that uses a
# CLAIM_TERMS word ("reviewed", "listed in Scopus", "archived in Portico") is about how the work was
# handled, not about the research, so it needs approval.
SELF_SUBJECT = re.compile(r"(?i)\b(this|our|these|the present|the)\s+(?:[\w-]+\s+){0,2}?(work|study|report|article|paper|commentary|case|analysis|review|manuscript|submission|research|piece|findings|results|preprint|journal|publication|letter|perspective|version|verdict|note|brief|essay|editorial|issue|volume|series|venue|contribution|document|page|text|write-?up|description|overview)\b")
# A body line that opens with a metadata label ("Identifier", "DOI:", "Reviewer: ...") speaks for the
# journal, not for the research, so it needs approval like the article header does.
BODY_LABEL = re.compile(r"(?i)^\W*((article )?(identifiers?|doi|reviewers?(\s+(\d+|[a-z]))?|(first|second|third|fourth|fifth|lead|external|independent)\s+reviewer|reviewed by|referees?|handling editor|editor|issn|citation|cite as|e-?location|article number|received|accepted|published|indexing|indexed( in)?|abstracted and indexed( in)?|archiving|archived( in)?|article history)\b\s*(:|$)|(reviewed|refereed|vetted|accepted|handled|edited|approved|checked) by\b)")
# A published review's own critique (after its first heading) is the reviewer's prose. Only wording
# about the journal, a DOI, indexing, publication decisions or a metadata label needs approval there.
REVIEW_PAGE = re.compile(r"^articles/[^/]+/reviews/[^/]+\.html$")
REVIEW_BODY_FLAGS = re.compile(r"(?i)\bcrossref\b|\bissn\b|impact factor|\bindex(ed|ing)\b|augmented intelligence|\b(this|our) journal\b|editorial board|"
                               r"\b(accept\w*|reject\w*|decisions?|decided|approv\w*|for publication|editors?|editorial)\b|\b(certif|endors|accredit)\w*")
# The article-body terms minus the plain words a reviewer uses ("reviewer", "review"), plus indexers,
# archives and standards bodies, which a critique has no reason to name about the article.
REVIEW_PAGE_TERMS = re.compile(r"(?i)peer[\s-]?review|\brefere(es?|ed|eing)\b|double[\s-]blind|single[\s-]blind|\bblind\w* review|"
                               r"\b(google scholar|pubmed|medline|pmc|scopus|web of science|doaj|embase|portico|lockss|clockss|zenodo|"
                               r"internet archive|cope|icmje|oaspa|wame|crossmark|ithenticate|openalex)\b|"
                               r"\b(listed|included|archived|preserved|deposited|registered|abstracted)\s+(in|with|by|on)\b|\brounds? of (review|revision)\b|"
                               r"\b(meets|complies with|follows|adheres to)\b[^.;|]{0,30}\b(standards?|guidelines?|principles?)\b|\b(went|is now|goes) (online|final|live)\b")
PDF_INTRO = re.compile(r"\b1\.(?:\s|\s\|\s)+Introduction\b")


def pdf_body_start(text, page):
    """Where the research text starts in a PDF's joined fragments: at the heading of the page's
    first section after the Abstract (its second <h2>), whatever it is called."""
    heads = re.findall(r"(?s)<h2\b[^>]*>(.*?)</h2>", read(page)) if page else []
    if len(heads) >= 2:
        words = re.findall(r"\w+|[^\w\s]", norm(unescape(re.sub(r"<[^>]+>", " ", heads[1]))))   # the PDF text is norm()ed too
        if words:
            m = re.search(r"(?:\s|\s\|\s)*".join(map(re.escape, words)), text)
            if m:
                return m
    return PDF_INTRO.search(text)


REF_KEYS = {}   # label: keys of fragments that are in an article's reference list
REF_SPAN = {}   # label: (start, end) of an article's reference list, in its raw HTML or its PDF's joined text


def article_body_fragments():
    """{label: keys} of fragments that appear only in an article's research text: from the section
    after the Abstract up to Declarations, and the References list. That prose is the author's;
    the journal's own wording (pages, title, byline, abstract, declarations, permalink, running
    headers and footers, metadata) must be approved line by line."""
    out = {}
    for f in ARTICLES:
        raw = read(f)
        h2 = [m.start() for m in re.finditer(r"<h2\b", raw)]
        if len(h2) < 2:
            continue
        # The research text ends at Declarations or at an Acknowledgments heading, whichever comes first.
        # Headings are found by their text, numbered or not, whatever their id ("6. Declarations").
        stop = min(re.finditer(r'(?i)<h2\b[^>]*>\s*(?:\d+\.?\s*)?Declarations\b|<h[2-4]\b[^>]*>\s*(?:\d+\.?\s*)?Acknowledge?ments?\b', raw), key=lambda m: m.start(), default=None)
        body = raw[h2[1]:stop.start()] if stop else ""
        refs = re.search(r'(?is)<h2\b[^>]*>\s*(?:\d+\.?\s*)?References\b.*?(?=<h2\b|</section>|<footer\b|</main>|$)', raw)
        own = raw[:h2[1]] + (raw[stop.start():refs.start()] if stop and refs else "") + (raw[refs.end():] if refs else "")
        body += refs.group(0) if refs else ""
        REF_KEYS[rel(f)] = {claim_key(x) for x in markup_fragments(refs.group(0))[0]} if refs else set()
        REF_SPAN[rel(f)] = refs.span() if refs else None
        out[rel(f)] = {claim_key(x) for x in markup_fragments(body)[0]} - {claim_key(x) for x in markup_fragments(own)[0]}
    for f in FILES:
        if REVIEW_PAGE.match(rel(f).replace(os.sep, "/")):
            raw = read(f)
            h2 = re.search(r"<h2\b", raw)
            if not h2:
                continue
            end = re.search(r"<footer\b|</main>", raw[h2.start():])
            stop = h2.start() + end.start() if end else len(raw)
            own = raw[:h2.start()] + raw[stop:]
            out[rel(f)] = {claim_key(x) for x in markup_fragments(raw[h2.start():stop])[0]} - {claim_key(x) for x in markup_fragments(own)[0]}
    pages = dict(article_pdfs())
    html_own = {}
    for f in ARTICLES:
        raw = read(f)
        allk = {claim_key(x) for x in markup_fragments(raw)[0]}
        html_own[f] = allk - out.get(rel(f), set())
    for label, page, frags in corpus():
        if page in pages and label == rel(pages[page]):
            text = " | ".join(frags)
            a = pdf_body_start(text, page)
            # Headings open a fragment ("Declarations Funding.", "References [1] ..."); the same word
            # inside a sentence or table does not end the research text.
            dm = re.search(r"(?:^|\| )(?:\d+\.\s*)?Declarations(?=\s*(?:\||$|[A-Z][a-z]+\.))", text[a.end():]) if a else None
            d = a.end() + dm.start() if dm else -1
            rm = re.search(r"(?:^|\| )(?:\d+\.\s*)?References(?=\s*(?:\[\d|\d+\.\s|\||$))", text[max(d, 0):])
            r = max(d, 0) + rm.start() if rm else -1
            ack = re.search(r"(?:^|\|)\s*(?:\d+\.\s*)?Acknowledge?ments?\s*(?=\||$)", text[a.end():]) if a else None
            if ack and (d < 0 or a.end() + ack.start() < d):
                d = a.end() + ack.start()
            if not a or d < a.start():
                continue
            body = text[a.start():d] + (text[r:] if r > d else "")
            own = text[:a.start()] + text[d:r if r > d else len(text)]
            keys = [claim_key(x) for x in frags]
            repeated = {k for k in keys if keys.count(k) > 1}   # running headers and footers
            REF_KEYS[label] = {claim_key(x) for x in text[r:].split(" | ")} if r > d else set()
            REF_SPAN[label] = (r, len(text)) if r > d else None
            out[label] = {claim_key(x) for x in body.split(" | ")} - {claim_key(x) for x in own.split(" | ")} - repeated - html_own.get(page, set())
    return out


def claim_key(fragment):
    return re.sub(r"[^0-9a-z]+", "", norm(fragment).casefold())


LEDGER = os.path.join(ROOT, "tests", "approved_claims.txt")


# A ledger line may carry tags in front. Sentences that read as being about every article
# (universal_claims) must be tagged by the person who approves them, once for each kind the check
# flags: [every-article-doi] or [every-article-reviewed] for a true every-article claim, which then
# fails again as soon as an article lacks a DOI or a review, and [not-universal-doi] or
# [not-universal-reviewed] for a sentence that only looks like one ("new articles and open reviews").
# A tag covers its own kind only, so a line that waives the review check is still checked for DOIs.
# Every line that mentions a DOI or review must carry a tag for that kind, so the approver decides
# whether it is an every-article claim; the wording checks below are only a backstop.
# [every-review-doi] is for a line that says every published review has a DOI.
TAG_NAMES = ("every-article-doi", "every-article-reviewed", "every-review-doi", "not-universal-doi", "not-universal-reviewed", "own-doi", "not-own-doi")
KIND_WORDS = {"doi": r"(?i)\bDOIs?\b|\bcrossref\b|\bdigital object identifiers?\b|\bpersistent identifiers?\b",
              "reviewed": r"(?i)review|\breferee|\bvetted\b"}
KIND_TAGS = {"doi": {"every-article-doi", "every-review-doi", "not-universal-doi"}, "reviewed": {"every-article-reviewed", "not-universal-reviewed"}}
LEDGER_TAG = re.compile(r"^(?:\[(?:" + "|".join(TAG_NAMES) + r")\]\s*)+")


def approved_claims():
    lines = [LEDGER_TAG.sub("", l.strip()) for l in read(LEDGER).splitlines()]
    return {claim_key(l): l for l in lines if l and not l.startswith("#")}


def ledger_tags():
    """{claim_key: set of tags}"""
    out = {}
    for l in read(LEDGER).splitlines():
        m = LEDGER_TAG.match(l.strip())
        if m:
            # The same wording on two lines keeps the tags of both, so a later copy cannot drop a tag.
            out.setdefault(claim_key(LEDGER_TAG.sub("", l.strip())), set()).update(re.findall(r"\[([\w-]+)\]", m.group(0)))
    return out


def kind_text(text):
    """Text for the kind-word test: a host such as doi.org or search.crossref.org, bare or in a web
    address, counts as its words ("doi org"), so "Every article has a doi.org link" needs a tag."""
    text = re.sub(r"(?i)\b(?:https?://)?((?:[\w-]+\.)+(?:org|com|net|io|info|us)\b)\S*", lambda m: " " + m.group(1).replace(".", " ") + " ", text)
    return no_links(text)


def ledger_tag_problems():
    """Lines whose tags are unknown or contradict each other."""
    out = []
    for n, l in enumerate(read(LEDGER).splitlines(), 1):
        l = l.strip()
        if l.startswith("#"):
            continue
        rest = LEDGER_TAG.sub("", l)
        if re.match(r"\[[\w\s-]*\]", rest):
            out.append(f"tests/approved_claims.txt line {n}: unknown tag {rest.split(']')[0]}]; use one of {', '.join('[' + t + ']' for t in TAG_NAMES)}")
        tags = ledger_tags().get(claim_key(rest), set())
        if not rest:
            continue
        for kind in ("doi", "reviewed"):
            if {"every-article-" + kind, "not-universal-" + kind} <= tags or kind == "doi" and {"every-review-doi", "not-universal-doi"} <= tags:
                out.append(f"tests/approved_claims.txt line {n}: tagged both as an every-article or every-review claim and [not-universal-{kind}]")
            if re.search(KIND_WORDS[kind], kind_text(rest)) and not tags & KIND_TAGS[kind]:
                out.append(f"tests/approved_claims.txt line {n}: mentions {'a DOI or Crossref' if kind == 'doi' else 'review'}, so tag it "
                           + ("[every-article-doi] (every article has a DOI), [every-review-doi] (every published review has a DOI) or [not-universal-doi]" if kind == "doi"
                              else "[every-article-reviewed] (every article has a published review) or [not-universal-reviewed]"))
        # The approver also says whether a DOI line claims a DOI for the article it is shown with ([own-doi]:
        # "Article DOI", "Inaugural: DOI registered") or not ([not-own-doi]); [own-doi] lines fail near any
        # article whose DOI is not registered, so approving one for the first article does not cover the next.
        if re.search(KIND_WORDS["doi"], kind_text(rest)) and len(tags & {"own-doi", "not-own-doi"}) != 1:
            out.append(f"tests/approved_claims.txt line {n}: mentions a DOI or Crossref, so tag it either [own-doi] (it says the article it is shown with has a DOI) or [not-own-doi]")
    return out


def universal_problems(kind, missing):
    """Fragments that claim, or read as claiming, that every article has a DOI ("doi") or a review
    ("reviewed") while `missing` articles lack one. A tagged ledger line decides; an untagged one fails."""
    tags = ledger_tags()
    thing = UNIVERSAL_DOI if kind == "doi" else UNIVERSAL_REVIEW
    out = []
    for label, _, frags in corpus():
        if label.endswith("(OCR)"):
            continue
        for fr in frags:
            t = no_links(norm(fr))
            # No wording lifts a hit here: "Every article receives a DOI when it is published" reads as a
            # deferral but is a claim about every published article, so whoever approves it tags it.
            hits = universal_claims(thing, t, loose_reverse=(kind == "doi"), lift=False)
            if kind == "reviewed":
                # "a peer-reviewed journal", "we publish peer-reviewed articles", but not a goal
                # ("we need at least 25 ... peer-reviewed articles").
                hits += [m.group(0) for m in re.finditer(r"(?i)\b(?:peer[\s-]?reviewed|refereed)\b,?\s+(?:(?:[\w-]+,?\s+){0,3}(?:journal|publication|venue|outlet|title)|(?:[\w-]+\s+){0,2}(?:articles|research|papers|work|studies|science|publication|venue|outlet|title|contributions|content|evidence|scholarship)\b)", t)
                         if not re.search(r"(?i)\b(not|no|never|until|unless|once|before|yet to|without|planned|will|if|may|would|eligible|need\w*|at least|require\w*|goal|aim\w*|\d+)\b",
                                          re.split(r"[.;!?·|]", t[max(0, m.start() - 60):m.start()])[-1])]
            if kind == "reviewed":
                for sent in re.split(r"(?<=[.;!?])\s+|\s+[|·]\s+", t):
                    if re.search(REVIEW_LABEL, sent) and not re.search(r"(?i):\W*(?:not yet|none|pending|planned|no\b)", sent):
                        hits.append(sent)
                    else:
                        m = re.search(JOURNAL_SUBJECT + r"[^.;!?]{0,100}?" + UNIVERSAL_REVIEW, sent, re.I)
                        if m:
                            hits.append(m.group(0))
            tag = tags.get(claim_key(fr), set())
            if "every-article-" + kind in tag:
                out.append(f"{label}: {fr!r} is approved as saying every article has {'a DOI' if kind == 'doi' else 'a published review'}, but {missing} do not")
            elif hits and "not-universal-" + kind not in tag:
                out.append(f"{label}: {fr!r} reads as saying every article has {'a DOI' if kind == 'doi' else 'a published review'} ({hits[0]!r}), but {missing} do not. "
                           f"If it does say that, it must wait; if it does not, add [not-universal-{kind}] to its line in tests/approved_claims.txt")
    return out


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


# A sentence that says something of every article ("Every article has a DOI", "Articles carry
# Crossref DOIs", "All articles are peer reviewed"). It stays true only while every article has the
# thing, so it is checked against the registry and the review links, not just the ledger.
ALL_ARTICLES = (r"(?:\b(?:every|all|each|our)\b[^.;|]{0,40}?\b(?:articles?|papers?|publications?|reports?|work|contributions?|content|stud(?:y|ies)|manuscripts?|pieces?|research|submissions?|verdicts?|notes?|commentar(?:y|ies)|essays?|items?|outputs?|volumes?|issues?)\b|\b(?:articles|papers|publications|contributions|studies|manuscripts)\b"
                r"|\b(?:everything|all)\s+(?:that\s+)?(?:we|the journal|augmented intelligence)\s+publish(?:es)?\b)")
EVERY_ARTICLE = (r"(?:\b(?:every|all|each|our)\b[^.;|]{0,20}?\b(?:articles?|papers?|publications?|reports?|work|contributions?|content|stud(?:y|ies)|manuscripts?|pieces?|research|submissions?|verdicts?|notes?|commentar(?:y|ies)|essays?|items?|outputs?|volumes?|issues?)\b"
                 r"|\b(?:everything|all)\s+(?:that\s+)?(?:we|the journal|augmented intelligence)\s+publish(?:es)?\b)")   # "DOIs for every article", not "peer-reviewed articles"
DEFERRAL = re.compile(r"(?i)\b(not|no|none|never|will|would|once|until|when|after|planned|plan|may|eligible|yet|future|later|pending|soon|intend\w*|aim\w*|goal|lack\w*|without|missing|unless)\b")


LATER = re.compile(r"(?i)^\W*(?:\w+\s+){0,2}?(once|until|when|after|planned|pending|soon|later|in (the )?future|not yet|yet to|eventually)\b")
UNIVERSAL_BEFORE = re.compile(r"\b(not|no|never|until|unless|once|before|yet to|without|planned|will|if|may|would|eligible)\b", re.I)
# What a universal clause can tie to every article. "review status" and "review record" are what
# every article states, not a claim that it was reviewed.
UNIVERSAL_DOI = r"\b(?:DOIs?(?!\s+(?:status|not yet))|digital object identifiers?|crossref|deposit\w*|registered|registration|persistent identifiers?|identifiers?|citable)\b"
# Review in any wording: "assessed by an independent expert", "scrutinized", "checked by a clinician".
UNIVERSAL_REVIEW = (r"\b(?:peer[\s-]?review\w*|review(?:s|ed)?(?!\s+(?:status|record))|refere\w*|vett\w*|reviewers?|assess\w*|critiqu\w*|"
                    r"evaluat\w*|scrutini[sz]\w*|apprais\w*|examined|inspected|checked|validated|verified|judged|"
                    r"(?:expert|external|independent|specialist|outside)\s+(?:feedback|input|scrutiny|eyes|opinion|evaluation|assessment|critique|sign[\s-]?off)|"
                    r"approved\s+by|sign(?:s|ed|ing)?[\s-]+off|read\s+by)\b")
# The journal as the subject of a review claim ("Augmented Intelligence is peer reviewed", "We publish
# after independent peer review", "Work published here is refereed"), or a "Peer review:" label: these
# speak for every article as much as "all articles" does.
JOURNAL_SUBJECT = r"(?i)\b(?:augmented intelligence(?!'s)|(?:an?|the|this|our)\s+(?:[\w-]+\s+){0,2}?journal(?!'s)|we\s+(?:only\s+)?(?:publish|accept|release|print|run|use|apply|practi[cs]e)\w*|(?:work|research|everything|anything|papers?|articles?|content)\s+(?:that\s+)?(?:we\s+)?(?:publish|published|appearing|appears))\b"
REVIEW_LABEL = r"(?i)^\W*(?:open\s+|peer[\s-]?|independent\s+|external\s+)?review(?:ed|ing)?(?:\s+(?:process|model|policy|status))?\s*:"


DOI_END = r"(?![\w/-]|\.[\w/-])"  # 10.84068/augint.1 is not inside .10, and may end a sentence


def no_links(text):
    """Text with web addresses and the site's own paths taken out: a sitemap entry for
    articles/<slug>/reviews/review-1.html is not a claim that articles were reviewed."""
    text = OWN_LINKS.sub(" ", re.sub(r"(?i)\bhttps?://\S+|\bwww\.\S+", " ", text))
    # A path starts with / or ./ or ends with /; "DOI/permalink" or "reviewed/approved" is two words.
    text = re.sub(r"(?<![\w@])(?:\.{0,2}/(?:[\w.-]+/)*[\w.-]*|(?:[\w.-]+/)+)(?![\w/])", " ", text)
    text = text.replace("/", " ")
    # A point inside a token ("CC BY 4.0", "e.g.") does not end a clause; only a point before a space does.
    return re.sub(r"\.(?=[^\s.])", "", text)


def universal_claims(thing, text, loose_reverse=False, lift=True):
    """Clauses that tie `thing` to every article, unless a negation or deferral sits between them or
    later in the same clause ("Articles will receive DOIs", "DOIs are assigned once registered")."""
    hits = []
    reverse = ALL_ARTICLES if loose_reverse else EVERY_ARTICLE
    for gi, pat in ((1, ALL_ARTICLES + r"([^.;|]{0,60}?)(" + thing + r")"), (2, r"(" + thing + r")([^.;,|]{0,40}?)" + reverse)):
        for m in re.finditer(pat, text, re.I):
            before = re.split(r"[.;!?·|]", text[max(0, m.start() - 40):m.start()])[-1]
            # Only a time deferral right after the claim ("DOIs are assigned once registered") lifts it;
            # a relative clause ("a DOI that will always resolve", "an editor who is not an author") does not.
            after = re.split(r"[.;,!?·|]", text[m.end():m.end() + 30])[0]
            if lift and (DEFERRAL.search(m.group(0)) or LATER.search(after) or UNIVERSAL_BEFORE.search(before)):
                continue
            hits.append(m.group(0))
    return hits


# Status wording about one article's own DOI. Only text about the article itself is read with it: the page
# header, its permalink and citation block, its footer, the PDF's front matter and permalink block, and the
# card, list item, feed entry or paragraph that lists it elsewhere. Research text and references are left to
# the ledger, since they may truly say that someone else's DOI is registered.
DOI_WORD = re.compile(r"(?-i:\bDOIs?\b)|(?i:\bpersistent identifiers?\b|\bregist\w*\s+(?:with|at|by)\s+crossref\b)")
# Only wording that defers this DOI lifts a clause: "DOI not yet registered", "DOI: pending", "no DOI yet",
# "will receive a DOI", "the journal's DOI". A "not" or "when" elsewhere in the clause ("DOI registered,
# not yet peer reviewed", "DOI registered when it went live") does not.
DOI_DEFERRED = re.compile(r"(?i)\b(?:DOIs?|persistent identifiers?)\W+(?:(?:is|status|registration|deposit)\W+)?"
                          r"(?:not\b|pending|planned|forthcoming|in progress|awaiting|to come|to be\b|tba\b|none\b)"
                          r"|\b(?:no|not yet|pending|planned|awaiting|will|once|until)\W+(?:[\w-]+\W+){0,3}(?:DOIs?|persistent identifiers?)\b"
                          r"|\bjournal(?:'s|\u2019s)?\s+(?:[\w-]+\s+)?DOI\b(?!.*\b(?:article|paper)\b)")
_WORK = r"(?:article|paper|manuscript|study|work|preprint)"
# A clause about the work's own DOI: "Its DOI ...", "This paper's DOI ...", "A DOI was registered for this
# article", "It has a DOI", "Citable via its DOI". "We found 37 had DOIs registered" is about other works.
OWN_WORK = re.compile(r"(?i)^\W*(?:its|our)\s+(?:[\w-]+\s+)?DOI\b"
                      r"|\b(?:this|the|our)\s+(?:[\w-]+\s+)?" + _WORK + r"(?:'s|\u2019s)\s+(?:[\w-]+\s+)?DOI\b"
                      r"|\bDOI\s+(?:for|of)\s+(?:this|the|our)\s+" + _WORK + r"\b"
                      r"|\bDOI\b.*\b(?:for|of|to)\s+(?:this|our)\s+" + _WORK + r"\b"
                      r"|\b(?:via|under|through)\s+its\s+(?:[\w-]+\s+)?DOI\b"
                      r"|^\W*(?:it|(?:this|our)\s+" + _WORK + r")\s+(?:is|was|has\s+been)\s+(?:now\s+)?registered\s+with\s+crossref\b"
                      r"|^\W*(?:it|(?:this|our)\s+" + _WORK + r")\s+(?:now\s+)?(?:has|carries|holds|gets|got)\s+(?:an?\s+|its\s+)?(?:[\w-]+\s+){0,3}DOI\b")
# A status label: "DOI ...", "Article DOI", "Status: DOI registered", "Crossref-registered DOI", "Has a Crossref DOI".
DOI_LABEL = re.compile(r"(?i)^\W*(?:[\w ]{0,24}:\s*)?(?:article\s+|crossref\s+)?(?:DOIs?|persistent identifiers?)\b"
                       r"|^\W*(?:has|with|carries)?\s*(?:an?\s+)?(?:[\w-]+\s+){0,2}(?:DOI|persistent identifier)\W*$"
                       r"|^\W*(?:[\w ]{0,24}:\s*)?(?:now\s+)?regist\w*\s+(?:with|at|by)\s+crossref\W*$")
OTHER_REGISTRY = re.compile(r"(?i)\b(?:DataCite|Zenodo|figshare|Dryad|OSF|PhysioNet|Mendeley Data|Software Heritage)\b")


def doi_status_claims(text):
    """Clauses in text about one article that show or claim a DOI for it: a DOI status label, or a clause
    about the work's own DOI that names no other registry, unless the clause defers the DOI. Titles and
    summaries about other works' DOIs ("Registered DOIs in trial reports", "37 had DOIs registered") pass."""
    clauses = [c.strip() for c in re.split(r"[.;|·•\n]+", text) if c.strip()]
    # A label on its own line ("DOI", "Article DOI:") is read with the value after it.
    merged = []
    for c in clauses:
        if merged and re.fullmatch(r"(?i)(article\s+|crossref\s+)?(DOIs?|persistent identifiers?)\W*", merged[-1]):
            merged[-1] += " " + c
        else:
            merged.append(c)
    return [c for c in merged if DOI_WORD.search(c) and not DOI_DEFERRED.search(c)
            and (DOI_LABEL.search(c) or (OWN_WORK.search(c) and not OTHER_REGISTRY.search(c)))]


def own_doi_lines_in(text):
    """Fragments of text that match a ledger line tagged [own-doi]: wording approved as true for the article
    it was written for ("Article DOI", "Inaugural: DOI registered"), which must not be reused for another."""
    own = {k for k, tags in ledger_tags().items() if "own-doi" in tags}
    return [f for f in fragments(text) if claim_key(f) in own] + [f for f in fragments(text, lines=True) if claim_key(f) in own]


def article_status_text(page):
    """The parts of an article page (and its PDF) that describe the article itself, not its research text."""
    raw = read(page)
    main = re.search(r"(?s)<main\b.*?</main>", raw)
    main = main.group(0) if main else raw
    head = re.split(r"(?i)<h2\b", main, maxsplit=1)[0]
    parts = [head] + re.findall(r'(?s)<section\b[^>]*id="cite".*?</section>', raw) + re.findall(r"(?s)<footer\b.*?</footer>", main)
    out = [unescape(re.sub(r"(?s)<[^>]+>", "\n", p)) for p in parts]
    for pg, pdf in article_pdfs():
        if pg == page and tool("pdftotext") and os.path.exists(pdf):
            t = norm(run("pdftotext", pdf, "-"))
            out.append(re.split(r"\bAbstract\b", t, maxsplit=1)[0])
            out.append(t.split("Permalink & citation", 1)[1] if "Permalink & citation" in t else "")
    return "\n".join(out)


def doi_block(path, raw, pos):
    """The smallest card, list item or feed entry (or, in a text file, paragraph) around pos."""
    if path.endswith((".html", ".xml")):
        spans = [(m.start(), m.end()) for m in re.finditer(r"(?s)<(article|li|entry|item|tr)\b[^>]*>.*?</\1>", raw) if m.start() <= pos < m.end()]
        spans = spans or [(m.start(), m.end()) for m in re.finditer(r"(?s)<p\b[^>]*>.*?</p>", raw) if m.start() <= pos < m.end()]
        return raw[min(spans, key=lambda x: x[1] - x[0])[0]:min(spans, key=lambda x: x[1] - x[0])[1]] if spans else None
    # Paragraphs and list items: a new block starts after a blank line or at a "- ", "* " or "1. " line.
    start = 0
    for m in re.finditer(r"\n(?=\s*\n|\s*(?:[-*]|\d+\.)\s)", raw + "\n"):
        if m.start() >= pos:
            return raw[start:m.start()]
        start = m.end()
    return raw[start:]


class TestNoMisrepresentation(unittest.TestCase):
    maxDiff = None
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
        r"\b(Crossref|membership)\b[^.;]{0,40}\b(application|approval)\b[^.;]{0,15}\b(pending|under review|being processed)\b",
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
        owner = {}
        for page in REGISTERED_ARTICLE_DOIS:
            folder = "/".join(page.split("/")[:2])   # articles/<slug>: an article and its reviews
            for d in registered(os.path.join(ROOT, page)) - registered(None):
                owner.setdefault(d, set()).add(folder)
        twice = {d: sorted(f) for d, f in owner.items() if len(f) > 1}
        self.assertEqual(twice, {}, "a DOI is registered for more than one article; each DOI has one landing page")
        for page, dois in REGISTERED_ARTICLE_DOIS.items():
            self.assertTrue(os.path.exists(os.path.join(ROOT, page)), f"REGISTERED_ARTICLE_DOIS names a page that does not exist: {page}")
            for d in registered(os.path.join(ROOT, page)):
                self.assertRegex(d, "^" + re.escape(CROSSREF_PREFIX) + r"/\S+$", f"{d} is not a DOI under our prefix")

    def test_only_registered_dois_appear(self):
        # A DOI under our prefix must be registered, and a page (or its PDF) may show only its own.
        # Third-party DOIs (references, data deposits) are other publishers' and may appear.
        everywhere = set().union(registered(None), *[registered(os.path.join(ROOT, p)) for p in REGISTERED_ARTICLE_DOIS])
        ours = re.escape(CROSSREF_PREFIX) + r"/[^\s<>\"'|]+"
        dois = lambda t: {m.group(0).rstrip(".,;:)]}\"'").lower() for m in re.finditer(ours, t, re.I)}
        article_body_fragments()   # fills REF_SPAN
        pdf_refs = {}
        for label, page, frags in corpus():
            text = " | ".join(frags)
            allowed = registered(page) if page and rel(page).startswith("articles" + os.sep) else everywhere
            folder = re.match(r"articles/[^/]+/", label.replace(os.sep, "/"))
            if folder and (not page or "/reviews/" in label.replace(os.sep, "/")):
                # Any other file in an article's folder (a citation .ris/.bib/.json, a review page) belongs to
                # that article (a review page may show the DOI of the article it reviews): it may show only the
                # DOIs registered for pages in that folder, so a copied
                # citation file cannot carry the first article's DOI into a new one.
                allowed = set().union(registered(None), *[registered(os.path.join(ROOT, k)) for k in REGISTERED_ARTICLE_DOIS if k.startswith(folder.group(0))])
            # An article's reference list may cite another of our registered articles by DOI
            # (Crossref asks members to link references); everywhere else a page shows only its own.
            span = REF_SPAN.get(label)
            cited = set()
            strip = lambda t, ds: re.sub("|".join(re.escape(d) + DOI_END for d in ds), " ", t, flags=re.I) if ds else t
            if span and label in (rel(a) for a in ARTICLES):
                raw = read(os.path.join(ROOT, label))
                refs = " | ".join(markup_fragments(raw[span[0]:span[1]])[0])
                cited = dois(refs) & everywhere
                text = " | ".join(markup_fragments(raw[:span[0]] + raw[span[1]:])[0]) + " | " + strip(refs, cited)
            elif span:
                cited = dois(text[span[0]:]) & everywhere
                pdf_refs[label] = cited
                text = text[:span[0]] + strip(text[span[0]:], cited)
            elif page and label.endswith(" (metadata and links)"):
                # A PDF's link targets: a cited article's DOI may be a link only if its reference list shows it.
                text = strip(text, pdf_refs.get(label[:-len(" (metadata and links)")], set()))
            found = dois(text)
            self.assertEqual(found - allowed, set(), f"{label} shows a DOI under our prefix that is not registered for it: {sorted(found - allowed)}")
            if page in ARTICLES and not (registered(page) - registered(None)):
                if REGISTERED_JOURNAL_DOI:
                    text = re.sub(re.escape(REGISTERED_JOURNAL_DOI), " ", text, flags=re.I)
                self.assertNotIn(CROSSREF_PREFIX, text, f"{label}: an article with no registered DOI must not show our prefix at all")

    def test_ledger_tags_are_known(self):
        self.assertEqual(ledger_tag_problems(), [], "\n".join(ledger_tag_problems()))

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
        # A review's DOI (keyed under articles/<slug>/reviews/...) is not an article DOI.
        has_article_doi = any(registered(a) - registered(None) for a in ARTICLES)
        if not has_article_doi and not REGISTERED_JOURNAL_DOI:
            for name in ["about.html", "index.html", "llms.txt", "README.md"] + [rel(a) for a in ARTICLES]:
                self.assertRegex(texts[name], "(?i)" + stated, f"{name} must say DOIs are not yet registered")
        else:
            stale = [r"\bNo journal-title or article DOI has been registered\b", r"\bnot yet have registered DOIs\b"]
            if has_article_doi:  # with only the journal DOI registered, these stay true
                stale += [r"\bindividual DOIs are not yet registered\b", r"\bNone are registered yet\b"]
            for label, text in texts.items():
                self.assertNotRegex(text, "(?i)" + "|".join(stale), f"{label} still says no DOI is registered")
        done = [a for a in ARTICLES if registered(a) - registered(None)]
        for a in ARTICLES:
            if a in done:
                continue
            # An approval for another article's "DOI registered" label must not carry over to this one.
            status = article_status_text(a)
            bad = doi_status_claims(status) + own_doi_lines_in(status)
            self.assertEqual(bad, [], f"{rel(a)} shows or claims a DOI for itself, but it is not in REGISTERED_ARTICLE_DOIS; say \"DOI not yet registered\"")
        # The same holds where another page lists that article: its card, list item, feed entry or paragraph.
        for a in ARTICLES:
            if a in done:
                continue
            slug = "articles/" + os.path.basename(os.path.dirname(a)) + "/"
            for f in FILES:
                relf = rel(f).replace(os.sep, "/")
                if relf.startswith(slug) or not f.endswith((".html", ".xml", ".txt", ".md")):
                    continue
                raw = read(f)
                for m in re.finditer(re.escape(slug), raw):
                    block = doi_block(f, raw, m.start())
                    if not block or any(s in block for s in ("articles/" + os.path.basename(os.path.dirname(b)) + "/" for b in ARTICLES if b != a)):
                        continue  # a block that names several articles is left to the ledger, where no generic "DOI registered" line is approved
                    # Summaries and deks may truly say other works' DOIs are registered, so a block is read for
                    # status labels and clauses about the work's own DOI only.
                    text = unescape(re.sub(r"(?s)<[^>]+>", "\n", unescape(block)))
                    bad = doi_status_claims(text) + own_doi_lines_in(text)
                    self.assertEqual(bad, [], f"{relf} shows or claims a DOI next to {rel(a)}, which has no registered DOI; say \"DOI not yet registered\"")
        reviews = sorted({local_target(h, a) for a in ARTICLES for h in parse(a).hrefs
                          if (local_target(h, a) or "").startswith(os.path.join(os.path.dirname(a), "reviews") + os.sep) and os.path.exists(local_target(h, a))})
        article_dois = set().union(*[registered(a) for a in ARTICLES])   # a review shown with its article's DOI has no DOI of its own
        undone = [rel(r) for r in reviews if not registered(r) - article_dois]
        if not reviews or undone:
            claims = [l.strip() for l in read(LEDGER).splitlines() if LEDGER_TAG.match(l.strip()) and "[every-review-doi]" in LEDGER_TAG.match(l.strip()).group(0)]
            self.assertEqual(claims, [], f"approved as saying every published review has a DOI, but {'no review is published' if not reviews else ', '.join(undone) + ' has none'}")
        if len(done) < len(ARTICLES):
            # Any clause that ties DOIs to every article, in either order, whatever the verb.
            bad = universal_problems("doi", len(ARTICLES) - len(done))
            self.assertEqual(bad, [], "\n".join(bad))
        slugs = {a: "articles/" + os.path.basename(os.path.dirname(a)) + "/" for a in ARTICLES}
        # Every registered DOI, an article's or a review's (keyed under articles/<slug>/reviews/...),
        # must sit with its own article: a copied card must not carry another article's DOI or review DOI.
        owners = {}
        for key in REGISTERED_ARTICLE_DOIS:
            mine = [a for a, s in slugs.items() if key.startswith(s)]
            self.assertTrue(mine, f"REGISTERED_ARTICLE_DOIS key {key} is not a page inside an article folder")
            owners[key] = mine[0]
        def links_article(f, block, slug):
            # The block names the article's folder, or (on a page inside it) links it by a relative path.
            if slug in block:
                return True
            here = os.path.dirname(rel(f))
            for h in re.findall(r"""href\s*=\s*["']([^"'#?]*)""", block):
                if h and not re.match(r"(?i)[a-z][\w+.-]*:|/", h):
                    target = os.path.normpath(os.path.join(here, h)).replace(os.sep, "/")
                    if target.rstrip("/") + "/" == slug or target == slug + "index.html":
                        return True
            return False
        for key, page in owners.items():
            for f in FILES:
                relf = rel(f).replace(os.sep, "/")
                if f in ARTICLES or not f.endswith((".html", ".xml", ".txt", ".md")) or relf == key:
                    continue
                # Inside the article's own folder only a review page is read, so a review page copied from the
                # article cannot show the article's DOI as if it were its own.
                if relf.startswith(slugs[page]) and not REVIEW_PAGE.match(relf):
                    continue
                raw = read(f)
                for d in registered(os.path.join(ROOT, key)) - registered(None):
                    for m in re.finditer(re.escape(d) + DOI_END, raw, re.I):
                        block = doi_block(f, raw, m.start())
                        # A copied card keeps the first article's DOI line; the DOI must sit with its own article only.
                        self.assertTrue(block and links_article(f, block, slugs[page]), f"{rel(f)} shows {d} outside a card, list item or paragraph that links its article")
                        others = [s for a, s in slugs.items() if a != page and s in block]
                        self.assertEqual(others, [], f"{rel(f)} shows {d} in the same block as another article: {others}")
        for a in done:
            own = sorted(registered(a) - registered(None))
            self.assertTrue(any("https://doi.org/" + d in [h.lower() for h in parse(a).hrefs] for d in own), f"{rel(a)} must link its registered DOI as https://doi.org/...")
            self.assertNotRegex(visible_text(a), STALE_DOI_STATUS, f"{rel(a)} still describes its DOI as pending")
        if ARTICLES and len(done) == len(ARTICLES):
            # Review DOIs may still be to come, so lines about reviews are left out.
            for label, _, frags in corpus():
                # Each fragment is read with its neighbours, so "Open review · DOI planned" counts as about a review.
                bad = [fr for i, fr in enumerate(frags)
                       if re.search(STALE_DOI_STATUS, fr) and not re.search(r"(?i)\breview", " ".join(frags[max(0, i - 1):i + 2]))]
                self.assertEqual(bad, [], f"{label} still describes a DOI as pending though every article has one")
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
            for para in re.split(r"\n\s*\n", ocr(img)):
                seen = words(para)
                extra = sorted({w for w in seen if len(w) >= 3 and w not in declared})
                self.assertEqual(extra, [], f"{rel(img)} shows words its sidecar does not declare: {extra}")
                if is_claim(" ".join(seen)):
                    flat = " " + " ".join(words(side)) + " "
                    self.assertIn(" " + " ".join(seen) + " ", flat, f"{rel(img)} shows {' '.join(seen)!r}; its sidecar must have that text, in that order")
            for m in CLAIM_TERMS.finditer(norm(ocr_hard(img)).lower()):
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
        body = article_body_fragments()
        for label, _, frags in corpus():
            text = " | ".join(frags)
            # In an article's research text and references a number range ("1200-1600 ms") is data;
            # there only a number near the word ISSN counts.
            def clean(t):
                t = re.sub(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b", " ", t)     # ORCIDs are not ISSNs
                t = re.sub(r"\b10\.\d{4,9}/[^\s|]+", " ", t)                       # nor are DOI suffixes
                t = re.sub(r"\b((19|20)\d\d)-((19|20)\d\d)\b", " ", t)                 # year ranges
                t = re.sub(r"\b\d+\s*[;:(]\s*\d+\)?\s*:\s*\d+-\d+\b", " ", t)               # volume:page ranges
                t = re.sub(r"\b(pp?\.|pages?)\s*\d+-\d+\b", " ", t, flags=re.I)
                t = re.sub(r"\b\d+-\d+\s+(words?|characters?|pages?|references?|figures?|tables?|participants?|patients?|cases?)\b", " ", t, flags=re.I)
                t = re.sub(r"\b\d+\s*\(\d+\)\s*,\s*\d+-\d+\b", " ", t)                           # APA: 12(3), 1001-1013
                t = re.sub(r"\b\d+\s*,\s*\d+-\d+(?=\s*(\(\s*(19|20)\d\d\s*\)|[.|]|$))", " ", t)     # 567, 1001-1013 (2019).
                return t
            t = clean(text)
            outside = clean(" | ".join(x for x in frags if claim_key(x) not in body.get(label, set())))
            nums = set(re.findall(r"\b\d{4}-?\d{3}[\dXx]\b(?=\W|$)", t))
            # A checksum-valid NNNN-NNNN anywhere (year and page ranges aside), or any eight digits
            # (spaced or not) near the word ISSN.
            near = r"(ISSN|serial number|international standard serial)"
            found = {x for x in nums if ("-" in x and valid_issn(x) and x in outside) or re.search(near + r".{0,40}?" + x, t, re.I)}
            found |= {m.group(2) for m in re.finditer(near + r".{0,40}?\b(\d{4}\s\d{3}[\dXx])\b", t, re.I)}
            if ISSN is None:
                self.assertEqual(found, set(), f"{label} shows an ISSN-like number before one is assigned: {sorted(found)}")
                self.assertIsNone(re.search(r"(?<![a-z])[ep]?-?ISSN(-L)?\b(?! not yet assigned)\W{0,12}\d", t, re.I), f"{label} shows an ISSN")
                self.assertIsNone(re.search(r"(?<![a-z])[\w.]*[ep]?-?issn(-l)?\s*[:=]\s*[\"']?\d|(name|property)=\S*issn\b", t, re.I), f"{label} carries ISSN metadata")
            else:
                self.assertEqual(found - {ISSN}, set(), f"{label} shows a number other than our ISSN: {sorted(found)}")
                self.assertNotRegex(text, r"(?i)\bISSN\b\W{0,4}(not yet|none|pending|to come)|\bno ISSN\b|\bISSN (has|is) not\b|\bnot yet (have|been assigned) an ISSN", f"{label} still says no ISSN is assigned")
        if ISSN is not None:
            self.assertTrue(re.fullmatch(r"\d{4}-\d{3}[\dX]", ISSN) and valid_issn(ISSN), f"ISSN {ISSN} fails the ISSN checksum")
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
        # Until an article links a published review, it must say "Not yet peer reviewed",
        # and its PDF must state the same review status as its page.
        status = lambda t: ((re.search(r"Review status:\s*([^.|\n]+)", re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s+", " ", t))) or [None, None])[1] or "").strip() or None
        pdfs = dict(article_pdfs())
        for f in ARTICLES:
            text = visible_text(f)
            st = status(text)
            self.assertIsNotNone(st, f"{rel(f)} must state 'Review status: ...'")
            own = os.path.join(os.path.dirname(f), "reviews") + os.sep
            reviews = [local_target(h, f) for h in parse(f).hrefs if (local_target(h, f) or "").startswith(own) and os.path.exists(local_target(h, f))]
            canon = (re.search(r'<link rel="canonical" href="([^"]+)"', read(f)) or [None, ""])[1]
            for r in reviews:
                # A review copied along with an article folder still points at the article it reviewed.
                back = {local_target(h, r) for h in parse(r).hrefs} if r.endswith(".html") else set()
                self.assertTrue(f in back or (canon and r.endswith(".html") and canon in read(r)),
                                f"{rel(r)} must link back to {rel(f)}, the article it reviews")
            ld = " ".join(re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', read(f), re.S))
            if not reviews:
                self.assertNotRegex(ld, r'"reviewedBy"', f"{rel(f)} names a reviewer in JSON-LD but links no published review")
                self.assertEqual(st.strip(), "Not yet peer reviewed", f"{rel(f)} links no published review, so its review status must be 'Not yet peer reviewed'")
            if f in pdfs and tool("pdftotext"):
                self.assertEqual(status(norm(run("pdftotext", pdfs[f], "-"))), st, f"{rel(pdfs[f])} states a different review status from its page")
        self.assertIn("Not yet peer reviewed", visible_text(os.path.join(ROOT, "editorial-policy.html")))
        unreviewed = [f for f in ARTICLES if not [h for h in parse(f).hrefs
                      if (local_target(h, f) or "").startswith(os.path.join(os.path.dirname(f), "reviews") + os.sep) and os.path.exists(local_target(h, f))]]
        if unreviewed:
            bad = universal_problems("reviewed", len(unreviewed))
            self.assertEqual(bad, [], "\n".join(bad))

    def test_owner_facts_stay_visible(self):
        # Facts the owner stated; changing them needs the owner, not a test edit.
        about = visible_text(os.path.join(ROOT, "about.html"))
        for fact in ("a Delaware corporation", "pulkit@auggiehealth.us", "Fees:"):
            self.assertIn(fact, about, f"about.html must keep the owner's fact {fact!r}")
        self.assertIn("mailto:pulkit@auggiehealth.us", parse(os.path.join(ROOT, "about.html")).hrefs, "about.html contact link must go to the owner's address")
        self.assertRegex(visible_text(os.path.join(ROOT, "editorial-policy.html")), r"(?i)complaints?\b.{0,200}appeals?|appeals?\b.{0,200}complaints?",
                         "editorial-policy.html must keep its complaints and appeals section")


    def test_masthead_lists_only_people_who_agreed(self):
        # The ledger approves wording such as "Editorial Board member", not who it is said of.
        names = set(MASTHEAD) | {"Seat open"}
        for f in HTML_FILES:
            raw = read(f)
            # A "Reviewer of record" card may show a named reviewer who agreed (CONTRIBUTORS); every
            # other card is a board or editor seat and needs MASTHEAD.
            reviewer_cards = {re.sub(r"\s+", " ", unescape(n)).strip() for n in
                              re.findall(r'(?s)class="role"[^>]*>\s*Reviewer of record\s*<[^>]*>\s*<[^>]*class="name"[^>]*>([^<]*)', raw)}
            cards = [re.sub(r"\s+", " ", unescape(n)).strip() for n in re.findall(r'class="name"[^>]*>([^<]*)', raw)]
            self.assertEqual(sorted(reviewer_cards - names - set(CONTRIBUTORS)), [], f"{rel(f)} shows a reviewer card for someone in neither MASTHEAD nor CONTRIBUTORS")
            self.assertEqual(sorted(set(cards) - names - (reviewer_cards & set(CONTRIBUTORS))), [], f"{rel(f)} shows a board or editor card for someone not in MASTHEAD")
            article = rel(f).startswith("articles" + os.sep) or rel(f).startswith("articles/")
            for m in re.finditer(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', raw, re.S):
                for role, name in json_people(json.loads(m.group(1))):
                    if role in EDITOR_ROLES or not article:
                        self.assertIn(name, MASTHEAD, f"{rel(f)} names {name!r} in JSON-LD as {role}, but only MASTHEAD people may be shown in that role")
                    else:
                        self.assertIn(name, set(MASTHEAD) | set(CONTRIBUTORS), f"{rel(f)} names {name!r} in JSON-LD who is in neither MASTHEAD nor CONTRIBUTORS")
            if article:
                # An article's JSON-LD editor, funder or sponsor must be stated in the article itself
                # ("Handling editor: ...", "Funding. ..."), so metadata never says more than the page.
                text = visible_text(f)
                for m in re.finditer(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', raw, re.S):
                    for role, name in json_roles(json.loads(m.group(1))):
                        if role in ("editor", "accountablePerson"):
                            self.assertRegex(text, r"(?i)\beditor\b[^.|]{0,40}" + re.escape(name), f"{rel(f)} names {name!r} as JSON-LD {role}, but the page does not name them as its editor")
                        elif role in ("funder", "sponsor"):
                            self.assertRegex(text, r"(?i)\b(funding|funded|sponsor\w*)\b[^|]{0,200}" + re.escape(name), f"{rel(f)} names {name!r} as JSON-LD {role}, but its Funding statement does not")
            orcids = set(re.findall(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b", raw))
            known = set(MASTHEAD.values()) | ({v for v in CONTRIBUTORS.values() if v} if article else set())
            self.assertEqual(sorted(orcids - known), [], f"{rel(f)} shows an ORCID iD of someone not in MASTHEAD{' or CONTRIBUTORS' if article else ''}")
        board = re.search(r"Editorial Board:\s*(.*?)(?:\.\s|$)", visible_text(os.path.join(ROOT, "about.html")))
        if board:
            listed = {n for n in MASTHEAD if n in board.group(1)}
            rest = board.group(1)
            for n in listed:
                rest = rest.replace(n, "")
            self.assertIsNone(re.search(r"\b[A-Z][a-z]+ [A-Z][a-z]+\b", re.sub(r"ORCID[\s\d-]*X?", "", rest)), f"about.html Editorial Board names someone not in MASTHEAD: {board.group(1)}")

    def test_named_people_are_on_the_masthead(self):
        # Anyone shown with a degree or as "Dr." in the journal's own wording (pages, headers,
        # feeds, metadata) must be in MASTHEAD, i.e. has agreed in writing. Article bodies and
        # reference lists name other researchers and are left out.
        body = article_body_fragments()
        last = {n.split()[-1].casefold() for n in list(MASTHEAD) + list(CONTRIBUTORS)}
        person = re.compile(r"\bDr\.?\s+((?:[A-Z][\w'’.-]*\s+){0,2}[A-Z][\w'’-]+)|((?:[A-Z][\w'’.-]*\s+){0,3}[A-Z][\w'’-]+),\s*(?:MD|DO|PhD|MBBS|MPH|DrPH|PharmD|RN|NP|PA-C|DNP|MSc|MS|MA|BSc)\b")
        for label, _, frags in corpus():
            if label.endswith("(OCR)") or label.endswith(".css"):
                continue
            for s in frags:
                if claim_key(s) in body.get(label, set()) and not REVIEW_PAGE.match(label.replace(os.sep, "/")):
                    continue
                for m in person.finditer(norm(s)):
                    name = (m.group(1) or m.group(2)).split()[-1].strip(".").casefold()
                    self.assertIn(name, last, f"{label} names {m.group(0)!r}, who is in neither MASTHEAD nor CONTRIBUTORS (add them only with their written agreement)")

    def test_people_named_in_a_role_are_on_the_masthead(self):
        # "Handling editor: Jane Roe", "Our editorial board now includes Jane Roe": a person named
        # in the same clause as an editor or board role, in any file, must be in MASTHEAD; one named
        # as a reviewer or referee must be in MASTHEAD or CONTRIBUTORS. Reference lists ("Roe J,
        # editor") are left out.
        # In an article's research text (HTML or PDF) or a review's critique, the author may name
        # outside people in their own roles ("Holden Thorp, editor-in-chief of Science, wrote ..."),
        # so there only a clause about this journal or this piece of work is read.
        board = {n.split()[-1].casefold() for n in MASTHEAD}
        anyone = board | {n.split()[-1].casefold() for n in CONTRIBUTORS}
        body = article_body_fragments()
        for label, _, frags in corpus():
            if label.endswith("(OCR)") or label.endswith(".css"):
                continue
            refs = REF_KEYS.get(label, set())
            for s in frags:
                if claim_key(s) in refs:
                    continue
                authors = claim_key(s) in body.get(label, set())
                for clause in re.split(r"[.;|\u00a6\u00b7\n]\s|[;|\u00a6\u00b7\n]", norm(s)):
                    roles = {m.group(0).casefold() for m in ROLE_WORDS.finditer(clause)}
                    if not roles or (authors and not BODY_ROLE_SELF.search(clause)):
                        continue
                    for m, role in role_names(clause):
                        allowed = anyone if re.search(r"review|referee", role) else board
                        surname = m.group(0).split()[-1].casefold()
                        self.assertIn(surname, allowed, f"{label} names {m.group(0)!r} as {role}; "
                                      f"add them to {'MASTHEAD' if allowed is board else 'MASTHEAD or CONTRIBUTORS'} only with their written agreement")

    def test_role_check_reads_research_text_only_about_this_work(self):
        honest = ["Annette Flanagin, an executive editor at JAMA, has argued that authors stay accountable [3].",
                  "A survey by Mohammad Hosseini found that many peer reviewers already use chatbots.",
                  "Holden Thorp, editor-in-chief of Science, wrote that tools cannot be authors."]
        false = ["Our handling editor, Jane Roe, accepted this article.", "This article was reviewed by Jane Roe.",
                 "Reviewer 2: Jane Roe", "Jane Roe joined the editorial board of Augmented Intelligence."]
        for h in honest:
            self.assertFalse(any(BODY_ROLE_SELF.search(c) and list(role_names(c)) for c in re.split(r"[.;]\s", h)), h)
        for h in false:
            self.assertTrue(any(BODY_ROLE_SELF.search(c) and ROLE_WORDS.search(c) and list(role_names(c)) for c in re.split(r"[.;]\s", h)), h)
        # Naming a reviewer and a handling editor together: each name takes its own role.
        board = {n.split()[-1].casefold() for n in MASTHEAD}
        for line in ["Reviewer: Jane Roe, MD \u00b7 Handling editor: Parul Jindal, MD",
                     "Handled by Parul Jindal, MD, and reviewed by Jane Roe, MD",
                     "Peer reviewed by Jane Roe, MD, under handling editor Parul Jindal, MD",
                     "Jane Roe, MD (reviewer) \u00b7 Parul Jindal, MD (handling editor)"]:
            got = {m.group(0).split()[-1]: role for c in re.split(r"\s\u00b7\s", line) for m, role in role_names(c)}
            self.assertRegex(got.get("Roe", ""), r"review", line)
            self.assertRegex(got.get("Jindal", ""), r"editor|handled", line)
            self.assertIn("jindal", board)
        for line in ["Reviewer and handling editor: Jane Roe", "Jane Roe joined the editorial board",
                     "Handling editor and reviewer: Jane Roe", "Editorial board member and reviewer Jane Roe",
                     "Jane Roe (reviewer and editorial board member)", "Our reviewer Jane Roe is now handling editor for this article",
                     "Jane Roe (editor), Parul Jindal (reviewer)"]:
            self.assertTrue(any(not re.search(r"review", role) for m, role in role_names(line)), line)
        # Placeholders for anonymous reviewers are not people.
        for line in ["Reviewer 1: Anonymous Reviewer", "Reviewed by Jane Roe and an Anonymous Referee"]:
            self.assertNotIn("Anonymous", " ".join(m.group(0) for m, _ in role_names(line)), line)

    def test_other_publishers_dois_only_in_references(self):
        # A third-party DOI in metadata, JSON-LD or an article's header (title, byline, abstract)
        # would read as ours; the body (data deposits) and References may cite one.
        other = re.compile(r"\b10\.(?!" + re.escape(CROSSREF_PREFIX[3:]) + r"\b)\d{4,9}/[^\s<>\"'|]+", re.I)
        refs = set()
        for f in HTML_FILES:
            raw = read(f)
            h2 = [m.start() for m in re.finditer(r"<h2\b", raw)]
            cut = h2[1] if f in ARTICLES and len(h2) > 1 else -1   # the section after the Abstract
            if re.search(r"^articles/[^/]+/reviews/[^/]+\.html$", rel(f).replace(os.sep, "/")) and h2:
                cut = h2[0]   # a published review may cite literature after its first heading
            head = raw if cut < 0 else raw[:cut]
            self.assertEqual([m.group(0) for m in other.finditer(head)], [], f"{rel(f)} shows another publisher's DOI in its header or metadata")
            if cut >= 0:
                tail = raw[cut:]
                self.assertNotRegex(tail, r"<script", f"{rel(f)} has a script in its body")
                refs |= {m.group(0).rstrip(".,;:)]}").lower() for m in other.finditer(tail)}
        for label, page, frags in corpus():
            if label.endswith(".html") or label.endswith(".htm"):
                continue
            text = " | ".join(frags)
            if page in ARTICLES and label.endswith(".pdf"):
                m = pdf_body_start(text, page)
                cut = m.start() if m else text.rfind("Declarations")
                head = text if cut < 0 else text[:cut]
                self.assertEqual([m.group(0) for m in other.finditer(head)], [], f"{label} shows another publisher's DOI in its header or metadata")
                continue
            found = {m.group(0).rstrip(".,;:)]}").lower() for m in other.finditer(text)}
            allowed = refs if page in ARTICLES and label.endswith("(metadata and links)") else set()
            self.assertEqual(sorted(found - allowed), [], f"{label} shows another publisher's DOI outside a reference list")


class TestClaimsLedger(unittest.TestCase):
    maxDiff = None
    """Fail closed: any sentence about DOIs, Crossref, ISSN, indexing, archiving, membership,
    endorsements or peer review must match a line in tests/approved_claims.txt that a person has
    checked is true. A new false claim fails however it is worded, until someone approves it."""

    def test_every_file_has_a_reader(self):
        bad = unreadable_files()
        if bad:
            self.fail("published files the checks cannot read:\n  " + "\n  ".join(bad))

    def test_every_claim_is_approved(self):
        # Every phrase the journal publishes about itself (pages, article headers, metadata, feeds)
        # must be in the ledger, not just phrases that match CLAIM_TERMS: an everyday synonym such
        # as "expert-checked" or "searchable in major databases" fails until a person approves it.
        # An article's body is the author's research; there only CLAIM_TERMS phrases need approval.
        ok = approved_claims()
        exempt = article_body_fragments()
        sidecars = {rel(sidecar(i)) for i in images()}   # checked against their image instead
        missing = []
        for label, _, frags in corpus():
            if label.endswith("(OCR)"):
                continue  # OCR must match the sidecar exactly (see test_image_says_no_more_than_its_sidecar)
            body = exempt.get(label, set())
            prose_counts = not label.endswith(".css")   # image text is read through its sidecar
            for s in frags:
                k = claim_key(s)
                if k in ok:
                    continue
                if k in body and REVIEW_PAGE.match(label.replace(os.sep, "/")):
                    t = norm(s)
                    if (REVIEW_BODY_FLAGS.search(t) or BODY_DOI(t) or BODY_LABEL.search(t) or REVIEW_PAGE_TERMS.search(t)
                            or (is_claim(re.sub(r"(?i)\breview(?:ers?|s|ed)?\b", " ", s)) and SELF_SUBJECT.search(t))):
                        missing.append(f"{label}: {s}")
                elif k in body:
                    t = norm(s)
                    if (REVIEW_WORD.search(t) and k not in REF_KEYS.get(label, set())) or SELF_HANDLED.search(t) or SELF_REFERENCE.search(t) or BODY_TERMS.search(t) or BODY_DOI(t) or BODY_LABEL.search(t) or (is_claim(s) and SELF_SUBJECT.search(t)):
                        missing.append(f"{label}: {s}")
                elif is_claim(s) or (prose_counts and is_prose(s) and not (label in sidecars and re.match(r"#|sha256:", s))):
                    missing.append(f"{label}: {s}")
        if missing:
            self.fail("wording not in tests/approved_claims.txt (add a line only after checking it is true):\n  " + "\n  ".join(missing))

    def test_no_stale_approvals(self):
        # Every approved line still appears somewhere, so the ledger stays a list of what the site says.
        if not all(tool(t) for t in ("pdftotext", "pdfinfo")):
            self.skipTest("pdftotext/pdfinfo not installed; PDF text not read")
        used = {claim_key(s) for label, _, frags in corpus() for s in frags}
        stale = sorted(line for key, line in approved_claims().items() if key not in used)
        if stale:
            self.fail("approved lines no longer on the site; remove them from tests/approved_claims.txt:\n  " + "\n  ".join(stale))


class TestRegisteredInauguralDois(unittest.TestCase):
    def test_registered_doi_surfaces_match(self):
        path = os.path.join(ROOT, INAUGURAL_PATH)
        article_url = f"{SITE}/{INAUGURAL_PATH}"
        v = REGISTERED_ARTICLE_DOIS[INAUGURAL_PATH]   # a string or, as the README allows, a list
        article_doi = v if isinstance(v, str) else v[0]
        doi_url = f"https://doi.org/{article_doi}"
        journal_doi_url = f"https://doi.org/{JOURNAL_DOI}"
        article = parse(path)
        self.assertEqual([c for n, c in article.meta if n == "citation_doi"], [article_doi])
        self.assertEqual([c for n, c in article.meta if n == "DC.identifier"], [doi_url])
        article_ld = next(json.loads(block) for block in article.jsonld
                          if json.loads(block).get("@type") == "ScholarlyArticle")
        self.assertEqual(article_ld["identifier"], doi_url)
        self.assertEqual(article_ld["isPartOf"]["identifier"], journal_doi_url)
        self.assertEqual(article_ld["url"], article_url)
        self.assertIn(doi_url, article.hrefs)
        self.assertIn(article_url, article.hrefs)
        self.assertIn(doi_url, re.search(r'<pre class="cite">(.*?)</pre>', read(path), re.S)[1])
        for file in ("index.html", "about.html"):
            self.assertIn(journal_doi_url, parse(os.path.join(ROOT, file)).hrefs)
        self.assertIn(doi_url, parse(os.path.join(ROOT, "index.html")).hrefs)
        for file in ("index.html", "about.html", "llms.txt", "README.md", INAUGURAL_PATH):
            self.assertNotRegex(visible_text(os.path.join(ROOT, file)), re.compile(
                r"do not yet have registered DOIs|none are registered yet|DOI registration: not yet completed", re.I))
        # "DOI not yet registered" stays honest for a later article, so it is banned only where the inaugural article is meant.
        self.assertNotRegex(visible_text(path), r"(?i)DOI not yet registered")
        slug = os.path.dirname(INAUGURAL_PATH) + "/"
        for file in ("index.html", "about.html", "llms.txt", "README.md"):
            raw = read(os.path.join(ROOT, file))
            for m in re.finditer(re.escape(slug), raw):
                block = doi_block(file, raw, m.start()) or ""
                self.assertNotRegex(unescape(re.sub(r"(?s)<[^>]+>", " ", block)), r"(?i)DOI not yet registered", f"{file} says the inaugural article's DOI is not yet registered")

    def test_atom_preserves_canonical_entry_identity(self):
        feed = ET.parse(os.path.join(ROOT, "feed.xml")).getroot()
        entries = feed.findall("{http://www.w3.org/2005/Atom}entry")
        ids = [entry.findtext("{http://www.w3.org/2005/Atom}id") for entry in entries]
        self.assertEqual(ids.count(f"{SITE}/{INAUGURAL_PATH}"), 1)
        self.assertFalse(any("doi.org" in value for value in ids))


class TestPdfMatchesPage(unittest.TestCase):
    """The PDF is a landing-page asset; claim checks above already read it. These check it agrees."""

    def test_pdf_states_what_the_page_states(self):
        if not tool("pdftotext"):
            self.skipTest("pdftotext not installed")
        for page, pdf in article_pdfs():
            text = re.sub(r"\s+", " ", norm(run("pdftotext", pdf, "-")))
            self.assertIsNone(re.search(r"\bdoi:\s*10\.", text, re.I), f"{rel(pdf)} uses the doi: prefix")
            front = re.split(r"\bAbstract\b", text, maxsplit=1)[0]  # the badge sits in the header; research text may name versions
            self.assertNotRegex(front, r"(?i)\bverified pub\b|\bLast pub\b|\bv\d+\.\d+\.\d+\s*·", f"{rel(pdf)} prints the site's release badge; hide it in the print CSS and rebuild")
            for stale in (r"Pending independent review",):  # wording the page dropped
                self.assertIsNone(re.search(stale, text, re.I), f"{rel(pdf)} has stale wording /{stale}/")
            own = sorted(registered(page) - registered(None))
            if own:
                links = rejoin_dois(text) + " " + pdf_hidden_text(pdf).lower()
                self.assertTrue(any(re.search(re.escape("doi.org/" + d) + DOI_END, links.lower()) for d in own), f"{rel(pdf)} must show its registered DOI as an https://doi.org link: rebuild it")
                self.assertNotRegex(text, STALE_DOI_STATUS, f"{rel(pdf)} still says its DOI is pending: rebuild it")
            else:
                self.assertRegex(text, r"Permalink & citation .{0,200}\bDOI not yet registered", f"{rel(pdf)} must say its DOI is not yet registered")


class TestDoiDisplay(unittest.TestCase):
    """Crossref display guidelines: full https://doi.org/ links, no doi: prefix."""

    def test_rejoin_dois_undoes_pdf_wraps(self):
        # pdftotext drops the hyphen when a line ends in one, so a registered DOI wrapped at its own
        # hyphen must still be recognised; a longer DOI must not be shortened into it.
        global REGISTERED_ARTICLE_DOIS
        saved = REGISTERED_ARTICLE_DOIS
        try:
            d = "10.84068/augint.deterministic-clinical-simulation"
            REGISTERED_ARTICLE_DOIS = {"articles/x/index.html": d}
            for wrapped in ("10.84068/augint.deterministic-clinicalsimulation", "10.84068/augint.deterministic-clinical- simulation",
                            "10.84068/augint.deter ministic-clinical-simulation"):
                self.assertEqual(rejoin_dois("see " + wrapped + " ."), "see " + d + " .")
            self.assertIn(d + "2", rejoin_dois("see " + d + "2 ."))
        finally:
            REGISTERED_ARTICLE_DOIS = saved

    def test_pdf_links_are_web_links(self):
        # A link built from the author's disk (file:///...) is dead for every reader.
        for _, pdf in article_pdfs():
            with open(pdf, "rb") as fh:
                raw = fh.read().decode("latin-1")
            uris = [re.sub(r"\\([0-7]{1,3})", lambda m: chr(int(m.group(1), 8)), u) for u in re.findall(r"/URI\s*\(((?:\\.|[^\\)])*)\)", raw)]
            bad = [u for u in uris if not re.match(r"(https?|mailto):", u)]
            self.assertEqual(bad, [], f"{rel(pdf)} has links that are not web addresses: {bad}")

    def test_no_doi_prefix_or_dx(self):
        for f in HTML_FILES:
            text = read(f)
            self.assertIsNone(re.search(r"\bdoi:\s*10\.", text, re.I), f"{rel(f)} uses doi: prefix")
            self.assertNotIn("dx.doi.org", text, f"{rel(f)} uses dx.doi.org")
            self.assertNotIn("http://doi.org", text, f"{rel(f)} uses http DOI link")

    def test_reference_dois_are_links(self):
        for f in ARTICLES:
            t = read(f)
            h2 = [m.start() for m in re.finditer(r"<h2\b", t)]
            refs = t[h2[1]:] if len(h2) > 1 else t[t.find('id="references"'):]   # the body and references
            for m in re.finditer(r"10\.\d{4,9}/[^\s<\"]+", refs):
                start = max(0, m.start() - 16)
                self.assertIn("doi.org/", refs[start:m.start()], f"{rel(f)} DOI in the body or references not shown as a https://doi.org link: {m.group(0)}")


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


SPECIALTY = re.compile(r"(?i)neurolog")
# Block-level tags; text between two of them is one block (a <br> or <span> does not split one).
BLOCK_TAG = re.compile(r"(?is)<(?:/?(?:p|li|h[1-6]|div|dd|dt|td|th|tr|figcaption|address|section|header|footer|article|nav|main|aside|ul|ol|dl|table|blockquote|figure|body|title)\b[^>]*|!--.*?--)>")


def is_masthead_person(text):
    folded = text.casefold()
    return any(n.casefold() in folded or n.split()[-1].casefold() in folded for n in MASTHEAD)


def specialty_claims(raw):
    """Text that describes a masthead person without a confirmed specialty: the words right after
    their name up to the end of that clause (", DO, MS, neurologist", "(neurology)"), the three
    words right before it ("Neurologist Pulkit Singhal"), and the next block when the name's own
    block is a bare name with degrees (a role line under a card or byline). A title, a citation or
    a co-author's affiliation in the same block is another clause and is not read."""
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\b[^>]*>", " \u00a6 ", raw)
    blocks = [" ".join(unescape(re.sub(r"<[^>]+>", " ", b)).split()) for b in BLOCK_TAG.split(raw)]
    blocks = [b for b in blocks if b]
    out = []
    for name in MASTHEAD:
        if name in MASTHEAD_SPECIALTIES:
            continue
        forms = [name, name.split()[-1]]
        pat = re.compile(r"(?i)\b(" + "|".join(map(re.escape, forms)) + r")\b")
        for i, b in enumerate(blocks):
            hits = list(pat.finditer(b))
            for m in hits:
                # A citation right after the name ("Singhal [1] ...", "Singhal (2026) ...") ends the clause.
                tail = re.split(r"(?i)\s+(?:and|&)\s+|[;\u00b7|\u00a6\u2022]|\.(?:\s|$)|\s*\[\d|\s*\((?:19|20)\d\d", b[m.end():])[0]
                head = " ".join(re.split(r"[;\u00b7|\u00a6\u2022:]|\.(?:\s|$)", b[:m.start()])[-1].split()[-3:])
                out.append(name + tail)
                if re.search(r"(?i)neurologist", head):
                    out.append(head + " " + name)
            if hits:
                bare = re.sub(r"(?i)\b(" + "|".join(map(re.escape, forms)) + r")\b|\b(DO|MD|MS|MSc|PhD|MPH|MBBS|ORCID)\b|[\d\-,.\s\u00b9\u00b2\u00b3\u2070-\u2079\u00a6]", "", b)
                if not bare and i + 1 < len(blocks) and len(blocks[i + 1].split()) <= 6:
                    out.append(blocks[i + 1])
    return out


def jsonld_people(node):
    if isinstance(node, dict):
        if node.get("@type") == "Person" or (isinstance(node.get("@type"), list) and "Person" in node["@type"]):
            yield node
        for v in node.values():
            yield from jsonld_people(v)
    elif isinstance(node, list):
        for v in node:
            yield from jsonld_people(v)


ROLE_WORDS = re.compile(r"(?i)\b(editors?([\s-]in[\s-]chief)?|editorial (board|team)|board members?|reviewers?|referees?|(peer[\s-])?reviewed by|refereed by|edited by|handled by)\b")
# Two or three capitalised words in a row, the usual shape of a person's name ("Jane Roe", "Jane Q. Roe").
PERSON_NAME = re.compile(r"\b[A-Z][a-z'\u2019-]+(?:\s+[A-Z]\.?)?(?:\s+[A-Z][a-z'\u2019-]+)+\b")
# In research text or a critique, a role clause about this journal or this piece of work.
BODY_ROLE_SELF = re.compile(r"(?i)\b(this|our|the present) (journal|article|paper|manuscript|submission|work|study|report|preprint|piece)\b|"
                            r"augmented intelligence|\bhandling editors?\b|\beditorial board\b|\bboard members?\b|"
                            r"\b(our|this journal's|the journal's) (editors?|reviewers?|referees?)\b|"
                            r"^\W*(\w+\s+)?(reviewer|referee|editor)s?\s*\d*\s*:|\b(reviewed|refereed|edited|handled|vetted|approved) by\b")

# A word that marks a capitalised phrase as an organisation, event or document, not a person.
ORG_WORD = re.compile(r"(?i)^(committee|council|association|society|college|university|department|school|institute|"
                      r"cent(er|re)|hospital|clinic|foundation|office|press|publishing|publications?|ethics|framework|"
                      r"week|check|letter|guidelines?|recommendations?|policy|policies|form|template|statement|"
                      r"system|service|services|program(me)?|project|group|network|initiative|consortium|federation|"
                      r"agency|ministry|commission|library|archive|index|database|registry|platform|portal|"
                      r"medicine|medical|science|sciences|research|review|reviews|editors?|journals?|board|team)$")

def role_names(clause):
    """Capitalised names that sit next to a role word, each with the role it holds: 'Handling
    editor: Jane Roe', 'board now includes Jane Roe', 'Jane Roe, associate editor', 'Editorial
    board: A and B'. Role words joined by 'and', 'or', '/' or ',' ('Handling editor and reviewer:',
    '(reviewer and editorial board member)') count together, and the strictest of them holds. A name
    takes the nearest role group before it and, unless that group belongs to the next name ('under
    handling editor B'), the nearest after it, so 'handled by A and reviewed by B' makes B a
    reviewer while 'reviewer X is now handling editor' makes X an editor. A list after 'role:'
    belongs to that role however long it runs. A name more than six words from every role word is
    not read as holding a role, and a phrase with an organisation word in it ('Committee on
    Publication Ethics') is not a person. Yields (match, role) pairs; a role naming an editor or
    the board wins over a reviewer role."""
    groups = []
    for m in ROLE_WORDS.finditer(clause):
        if groups and re.fullmatch(r"(?i)[\s,/&]*(?:(?:and|or|&|also|as well as|plus|members?)[\s,/&]+)*", clause[groups[-1][1]:m.start()]):
            groups[-1][1] = m.end()
            groups[-1][2].append(m.group(0).casefold())
        else:
            groups.append([m.start(), m.end(), [m.group(0).casefold()]])
    strictest = lambda roles: next((r for r in roles if not re.search(r"review|referee", r)), roles[0])
    names = []
    for m in PERSON_NAME.finditer(clause):
        words = m.group(0).split()
        if all(w.casefold().strip(".") in NOT_A_NAME for w in words):
            continue
        if any(ORG_WORD.match(w.strip(".,")) for w in words):
            continue
        names.append(m)
    for m in names:
        held = []
        before = [g for g in groups if g[1] <= m.start()]
        after = [g for g in groups if m.end() <= g[0]]
        if before:
            a, b, roles = before[-1]
            gap = clause[b:m.start()]
            # "(reviewer), Jane Roe": a role closed in brackets belongs to the name before it.
            if ":" in gap or (len(gap.split()) <= 6 and ")" not in gap):
                held += roles
        if after:
            a, b, roles = after[0]
            gap = clause[m.end():a]
            nxt = [n for n in names if n.start() >= b]
            owned = nxt and re.fullmatch(r"(?i)\s*(:|by)?\s*", clause[b:nxt[0].start()])
            if len(gap.split()) <= 6 and not owned:
                held += roles
        if held:
            yield m, strictest(held)

# Capitalised words that are not names: roles, the journal, the publisher, places, headings.
NOT_A_NAME = set("""a an the our this of and or for in on to at by with is are be will open seat seats
editor editors editorial board member members founding handling associate managing section guest deputy chief
reviewer reviewers referee referees review reviews peer named credited independent external
augmented intelligence auggie health inc journal article articles volume issue inaugural contents about
policy policies guidelines author authors aims scope submission submissions open access crossref orcid
google scholar pubmed omaha nebraska usa united states delaware creative commons attribution international
not yet none no vacant pending invited anonymous invitation conflict interest interests declarations funding""".split())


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
        # Only facts the owner gave about the people on the masthead: names, degrees, ORCIDs, roles.
        # No specialty or job title for them. An article may be about neurology, cite "JAMA
        # Neurology" or list a co-author's own department; the check is on the people, not topics.
        for f in HTML_FILES:
            raw = read(f)
            for claim in specialty_claims(raw):
                self.assertNotRegex(claim, SPECIALTY, f"{rel(f)} states a specialty the owner has not confirmed (add it to MASTHEAD_SPECIALTIES only once they confirm it): {claim[:120]!r}")
            for name, inst in re.findall(r'(?is)<meta\s+name="citation_author"\s+content="([^"]*)"\s*/?>\s*<meta\s+name="citation_author_institution"\s+content="([^"]*)"', raw):
                if is_masthead_person(unescape(name)) and not any(n.split()[-1] in name for n in MASTHEAD_SPECIALTIES):
                    self.assertNotRegex(inst, SPECIALTY, f"{rel(f)} gives {name} a specialty the owner has not confirmed")
            for block in parse(f).jsonld:
                for person in jsonld_people(json.loads(block) if isinstance(block, str) else block):
                    self.assertNotIn("jobTitle", person, f"{rel(f)} JSON-LD states a job title the owner has not confirmed")
                    if is_masthead_person(str(person.get("name", ""))) and person.get("name") not in MASTHEAD_SPECIALTIES:
                        self.assertNotRegex(json.dumps(person), SPECIALTY, f"{rel(f)} JSON-LD states a specialty the owner has not confirmed")
                self.assertNotIn("jobTitle", block, f"{rel(f)} JSON-LD states a job title the owner has not confirmed")
        # The same check on every other file (llms.txt, README.md, feed.xml, the PDF's text), one block per line.
        for label, _, frags in corpus():
            if label.endswith(".html") or label.endswith(".css"):
                continue
            for claim in specialty_claims("".join(f"<p>{html.escape(x)}</p>" for x in frags)):
                self.assertNotRegex(claim, SPECIALTY, f"{label} states a specialty the owner has not confirmed (add it to MASTHEAD_SPECIALTIES only once they confirm it): {claim[:120]!r}")

    def test_specialty_check_reads_each_persons_own_clause(self):
        honest = ['<pre class="cite">Singhal, P. (2026). A neurological examination simulator. Augmented Intelligence, 1.</pre>',
                  '<li><a href="/a">Teaching the neurological exam</a> <span class="byline">Pulkit Singhal, DO, MS \u00b7 2026-11-15</span></li>',
                  '<p class="authors">Pulkit Singhal, DO, MS\u00b9 and Jane Roe, MD\u00b2<br><span>\u00b9 Auggie Health Inc. \u00b2 Department of Neurology, Example University</span></p>',
                  '<p>Singhal P, Jindal P. Neurology teaching with simulators. JAMA Neurol. 2026;83:1-9.</p>',
                  '<p>[9] Jindal P, Singhal P. Simulated stroke codes. JAMA Neurology. 2026.</p>',
                  '<p class="authors">Pulkit Singhal, DO, MS\u00b9, Jane Roe, MD\u00b2</p><p>\u00b2 Department of Neurology, UNMC</p>',
                  '<li><a href="/b">Neurological examination findings in simulated patients</a> <span class="byline">Parul Jindal \u00b7 2026-12-20</span></li>',
                  '<p>We extend the event-sourced design of Singhal [1] to neurology board review.</p>',
                  '<p>In earlier work, Singhal (2026) described a neurological examination simulator.</p>']
        false = ['<p>Pulkit Singhal, DO, MS, neurologist</p>', '<p>Pulkit Singhal, DO, MS (Neurology)</p>',
                 '<p>Neurologist Pulkit Singhal</p>', '<p class="authors">Pulkit Singhal, DO, MS</p><p>Neurology attending</p>',
                 '<p>Dr. Singhal, a neurologist, edits the journal.</p>', '<p>Parul Jindal, Department of Neurology</p>',
                 '<p>Pulkit Singhal is a board-certified neurologist.</p>']
        for h in honest:
            self.assertEqual([c for c in specialty_claims(h) if SPECIALTY.search(c)], [], h)
        for h in false:
            self.assertTrue(any(SPECIALTY.search(c) for c in specialty_claims(h)), h)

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
