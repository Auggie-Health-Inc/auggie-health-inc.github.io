# augmented-intelligence
Augmented Intelligence — open-access scholarly journal published by Auggie Health Inc. Static site. Crossref DOIs will be registered once the publisher's Crossref membership is active.

## Checks
Run the Crossref-readiness checks before every change:

    python3 -m unittest discover -s tests -v

When Crossref membership becomes active or an ISSN is assigned, update `CROSSREF_MEMBER` / `ISSN` at the top of `tests/test_crossref_readiness.py` in the same change that updates the site wording.
