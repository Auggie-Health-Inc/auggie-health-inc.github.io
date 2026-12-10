# augmented-intelligence
Augmented Intelligence — open-access scholarly journal published by Auggie Health Inc. Static site. Crossref membership is active (publisher DOI prefix 10.84068). No journal-title or article DOI has been registered; no ISSN has been assigned.

## Checks
Run the Crossref-readiness checks before every change:

    python3 -m unittest discover -s tests -v

After editing an article page, rebuild its PDF so the two never drift (the tests check the PDF too):

    python3 -m pip install weasyprint pypdf   # once
    python3 scripts/build_pdf.py

After an actual registration, verify DOI resolution before publishing its citation metadata or link. Keep membership, DOI registration, ISSN assignment and peer-review status separate.

The checks read every published file: page source and visible text, every attribute, meta tags, JSON-LD, CSS, `llms.txt`, the feed, this README, each PDF's text, document info and links, and every image. A file type they cannot read fails the checks. They need `pdftotext`, `pdfinfo` (poppler) and `tesseract` (for example `brew install poppler tesseract`); without them the run fails, unless `ALLOW_MISSING_READERS=1` is set for a partial check.

- **Approved claims:** any sentence about DOIs, Crossref, ISSN, indexing, archiving, membership, endorsement or peer review must match a line in `tests/approved_claims.txt` (case, spacing and punctuation are ignored). Add a line only after checking that the statement is true, and remove lines the site no longer uses.
- **DOIs:** a DOI under our prefix must be registered. After a DOI resolves, add it to `REGISTERED_ARTICLE_DOIS` keyed by its page, for example `{"articles/<slug>/index.html": ["10.84068/<suffix>"]}`; that page and its PDF may show only their own DOIs, plus other publishers' DOIs. Put the journal's own DOI, once it resolves, in `REGISTERED_JOURNAL_DOI`.
- **ISSN:** when one is assigned, set `ISSN` in the tests and update every page that says none is assigned yet.
- **Images:** every image needs a sidecar `.txt` beside it that lists every line of text in the image and its sha256. Use a new file name for a new share image so social sites don't keep showing the old one.
- **Masthead:** add a person to `MASTHEAD` (name and ORCID iD) only after they agree in writing to serve; board cards, JSON-LD editors and ORCID iDs on journal pages must match it.
- **What the checks can't read:** SVG files, animated images, `data:` URIs and images, frames or scripts loaded from other sites fail the checks. Publish a PNG with a sidecar instead. Other publishers' DOIs belong in an article's body or References, not its header or metadata.
- **Scope:** the checks catch an honest edit that overstates the journal. They are not a defense against someone who sets out to hide a claim; anyone who can do that can also edit the tests, so review every change to `tests/`.
