# augmented-intelligence
Augmented Intelligence — open-access scholarly journal published by Auggie Health Inc. Static site. Crossref membership is active (publisher DOI prefix 10.84068). No journal-title or article DOI has been registered; no ISSN has been assigned.

## Checks
Run the Crossref-readiness checks before every change:

    python3 -m unittest discover -s tests -v

After editing an article page, rebuild its PDF so the two never drift (the tests check the PDF too):

    python3 -m pip install weasyprint pypdf   # once
    python3 scripts/build_pdf.py

After an actual registration, verify DOI resolution before publishing its citation metadata or link. Track verified article DOIs in `REGISTERED_ARTICLE_DOIS`. Keep membership, DOI registration, ISSN assignment and peer-review status separate.

The checks read everything a harvester sees: page source and visible text, meta tags, JSON-LD, `llms.txt`, the feed, this README, each PDF's text and document info, and each share image. With `pdftotext` and `tesseract` installed they also read the PDFs and the image itself; without them those parts are skipped.

- **DOIs:** any DOI outside an article's reference list must be a registered one. After a DOI resolves, add it to `REGISTERED_ARTICLE_DOIS` keyed by its article page, for example `{"articles/<slug>/index.html": "10.84068/<suffix>"}`. A page may then show only the DOI registered for it.
- **ISSN:** when one is assigned, set `ISSN` in the tests and replace every "ISSN not yet assigned".
- **Share image:** each `og:image` needs a sidecar `.txt` beside it that lists every line of text in the image and its sha256. Use a new file name for a new image so social sites don't keep showing the old one.
