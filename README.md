# augmented-intelligence
Augmented Intelligence — open-access scholarly journal published by Auggie Health Inc. Static site. Crossref DOIs will be registered once the publisher's Crossref membership is active.

## Checks
Run the Crossref-readiness checks before every change:

    python3 -m unittest discover -s tests -v

After editing an article page, rebuild its PDF so the two never drift (the tests check the PDF too):

    python3 -m pip install weasyprint pypdf   # once
    python3 scripts/build_pdf.py

When Crossref membership becomes active or an ISSN is assigned, update `CROSSREF_MEMBER` / `ISSN` at the top of `tests/test_crossref_readiness.py` in the same change that updates the site wording.
