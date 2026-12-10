# augmented-intelligence
Augmented Intelligence — open-access scholarly journal published by Auggie Health Inc. Static site. Crossref membership is active (publisher DOI prefix 10.84068). No journal-title or article DOI has been registered; no ISSN has been assigned.

## Checks
Run the Crossref-readiness checks before every change:

    python3 -m unittest discover -s tests -v

After editing an article page, rebuild its PDF so the two never drift (the tests check the PDF too):

    python3 -m pip install weasyprint pypdf   # once
    python3 scripts/build_pdf.py

After an actual registration, verify DOI resolution before publishing its citation metadata or link. Track verified article DOIs in `REGISTERED_ARTICLE_DOIS`. Keep membership, DOI registration, ISSN assignment and peer-review status separate.
