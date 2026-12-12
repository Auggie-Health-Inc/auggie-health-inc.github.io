"""Check crawl prerequisites without making a Google Scholar indexing claim."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
import os
from test_crossref_readiness import ARTICLES, ROOT, SITE, local_target, parse, read, registered, visible_text

# Set to True only once the index itself lists the journal's articles; the goal wording below then may change.
SCHOLAR_INCLUDED = False
PUBMED_INCLUDED = False


def has_review(file):
    """True once the article links a published review in its own reviews/ folder."""
    own = os.path.join(os.path.dirname(str(file)), "reviews") + os.sep
    return any((local_target(h, str(file)) or "").startswith(own) and os.path.exists(local_target(h, str(file))) for h in parse(file).hrefs)


class TestScholarReadiness(unittest.TestCase):
    def test_goals_are_not_indexing_claims(self):
        page=Path(ROOT)/"index.html"
        text=visible_text(page)
        terms = ["Indexing goals"]
        if not SCHOLAR_INCLUDED:
            terms += ["Google Scholar Readiness, not confirmed"]
        if not PUBMED_INCLUDED:
            terms += ["PubMed Longer-term goal", "an issue with at least five articles", "25 primary, peer-reviewed articles", "two-year publisher track record"]
        for term in terms:
            self.assertIn(term,text)
        self.assertIn("#indexing",parse(page).hrefs)

    def test_inaugural_paper_is_discoverable_from_home(self):
        home=Path(ROOT)/"index.html"
        for file in ARTICLES:
            meta=dict(parse(file).meta)
            source=read(file)
            human=visible_text(file)
            self.assertIn(meta["citation_abstract_html_url"].replace(SITE,""),parse(home).hrefs)
            self.assertIn(meta["citation_title"],human)
            self.assertIn(meta["citation_author"].split(", ")[1],human)
            self.assertNotRegex(meta.get("robots",""),r"noindex|nofollow")
            self.assertNotRegex(meta.get("googlebot",""),r"noindex|nofollow")
            self.assertRegex(source,r'<section class="abstract">\s*<h2>Abstract</h2>')
            if not registered(file) - registered(None):   # only a registered, resolving DOI may be declared
                self.assertNotIn("citation_doi",meta)
            if not has_review(file):
                self.assertIn("Not yet peer reviewed",human)
        self.assertRegex(read(Path(ROOT)/"robots.txt"),r"(?m)^User-agent: \*\s*\nAllow: /")

    @unittest.skipUnless(shutil.which("pdftohtml"), "Poppler not installed")
    def test_pdf_first_page_identifies_the_paper(self):
        for file in ARTICLES:
            meta=dict(parse(file).meta)
            pdf=Path(local_target(meta["citation_pdf_url"],file))
            self.assertLess(pdf.stat().st_size,5_000_000)
            x=subprocess.run(["pdftohtml","-f","1","-l","1","-xml","-stdout",str(pdf)],
                             check=True,capture_output=True,text=True)
            page=ET.fromstring(x.stdout).find("page")
            self.assertIsNotNone(page)
            sizes={node.attrib["id"]:int(node.attrib["size"]) for node in page.findall("fontspec")}
            first=[("".join(node.itertext()),sizes[node.attrib["font"]]) for node in page.findall("text")]
            # The title may wrap, so its opening words must sit in the largest text on page one.
            opening=" ".join(meta["citation_title"].split()[:4])
            title_first=[size for txt,size in first if opening in " ".join(txt.split())]
            self.assertTrue(title_first,"Cannot extract title from first page")
            self.assertEqual(max(title_first),max(size for _,size in first),"Article title should be the largest text on page one")
            author=meta["citation_author"]
            surname=author.split(",")[0].strip() if "," in author else author.split()[-1]
            self.assertTrue(any(surname in txt for txt,_ in first),f"{file}: page one must name the author {author}")
            if not has_review(file):
                self.assertIn("Not yet peer reviewed", " ".join(txt.strip() for txt,_ in first))
