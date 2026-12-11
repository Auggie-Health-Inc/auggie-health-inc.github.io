# augmented-intelligence
Augmented Intelligence — open-access scholarly journal published by Auggie Health Inc. Static site. Crossref membership is active (publisher DOI prefix 10.84068). No journal-title or article DOI has been registered; no ISSN has been assigned.

## Checks
Run the Crossref-readiness checks before every change:

    python3 -m unittest discover -s tests -v

After editing an article page, rebuild its PDF so the two never drift (the tests check the PDF too):

    python3 -m pip install weasyprint pypdf   # once
    python3 scripts/build_pdf.py

After an actual registration, verify DOI resolution before publishing its citation metadata or link. Track verified article DOIs in `REGISTERED_ARTICLE_DOIS`. Keep membership, DOI registration, ISSN assignment and peer-review status separate.

## DOI registration workflow

1. Prepare the metadata and verify each canonical landing page. Until the journal has an ISSN, use a distinct journal-title DOI in addition to the article DOI and include that journal-title DOI in article deposits. See [Crossref's ISSN and title DOI guidance](https://www.crossref.org/documentation/schema-library/markup-guide-metadata-segments/issn-isbn/).
2. Register through the publisher’s secure process. Wait for successful processing and verify that every DOI resolves to its intended canonical landing page. A receipt for an uploaded file or an active membership is not proof of registration.
3. Display the verified DOI in the visible citation, machine-readable metadata, and corresponding PDF. Re-run both Crossref and Scholar readiness checks. Registration does not change review status, ISSN status, or inclusion in an index.

Keep Crossref account roles, credential setup, and billing details out of this public repository.
