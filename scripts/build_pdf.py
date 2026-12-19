"""Rebuild each article's PDF from its HTML page, so the PDF never drifts
from the landing page. Run after any article edit:

    python3 -m pip install weasyprint pypdf   # once
    python3 scripts/build_pdf.py

Then run the tests: python3 -m unittest discover -s tests -v
"""
import glob
import os
import re
from html import unescape

import pypdf
import weasyprint
from weasyprint.urls import URLFetcher

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://auggie-health-inc.github.io"


class RepoFetcher(URLFetcher):
    """Serve the site's own files from this repo, not the live site."""

    def fetch(self, url, headers=None):
        for prefix in (SITE + "/", "file:///"):
            if url.startswith(prefix):
                rest = url[len(prefix):].split("#")[0].split("?")[0]
                for path in (os.path.join(ROOT, rest), "/" + rest):
                    if os.path.isfile(path):
                        return super().fetch("file://" + os.path.abspath(path), headers)
        return super().fetch(url, headers)


def meta(html, name):
    m = re.search(r'<meta name="%s" content="([^"]*)"' % re.escape(name), html)
    return unescape(m.group(1)) if m else ""


for page in sorted(glob.glob(os.path.join(ROOT, "articles", "*", "index.html"))):
    html = open(page, encoding="utf-8").read()
    pdf_url = meta(html, "citation_pdf_url")
    if not pdf_url.startswith(SITE + "/"):
        continue
    out = os.path.join(ROOT, pdf_url[len(SITE) + 1:])
    tmp = out + ".tmp"
    weasyprint.HTML(filename=page, base_url=SITE + "/" + os.path.relpath(page, ROOT).replace(os.sep, "/"), url_fetcher=RepoFetcher(), media_type="print").write_pdf(tmp)
    w = pypdf.PdfWriter(clone_from=tmp)
    w.add_metadata({"/Title": meta(html, "citation_title"),
                    "/Author": "; ".join(unescape(a) for a in re.findall(r'<meta name="citation_author" content="([^"]*)"', html))})
    w.write(out)
    os.remove(tmp)
    print("built", os.path.relpath(out, ROOT), len(pypdf.PdfReader(out).pages), "pages")
