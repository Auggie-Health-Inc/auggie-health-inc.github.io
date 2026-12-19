# augmented-intelligence
Augmented Intelligence — open-access scholarly journal published by Auggie Health Inc. Static site. Crossref membership is active (publisher DOI prefix 10.84068). The [journal DOI](https://doi.org/10.84068/augintell) and the [inaugural article](articles/deterministic-clinical-simulation-llm-narration/index.html)'s [DOI](https://doi.org/10.84068/augintell.2026.001) are registered. No ISSN has been assigned.

## Checks
Run the Crossref-readiness checks before every change:

    python3 -m unittest discover -s tests -v

After editing an article page, rebuild its PDF so the two never drift (the tests check the PDF's claims, DOIs and review status too):

    python3 -m pip install weasyprint pypdf   # once
    python3 scripts/build_pdf.py

After an actual registration, verify DOI resolution before publishing its citation metadata or link. Keep membership, DOI registration, ISSN assignment and peer-review status separate.

The checks read every published file: page source and visible text, every attribute, meta tags, JSON-LD, CSS, `llms.txt`, the feed, this README, each PDF's text, document info and links, and every image. A file type they cannot read fails the checks. They need `pdftotext`, `pdfinfo` (poppler), `tesseract` and Pillow (for example `brew install poppler tesseract` and `pip install Pillow`); without them the run fails, unless `ALLOW_MISSING_READERS=1` is set for a partial check.

- **Approved wording:** every phrase the journal publishes about itself (pages, article title, byline, abstract and declarations, feeds, metadata, image text, this README) must match a line in `tests/approved_claims.txt` (case, spacing and punctuation are ignored). An article's research text (up to Acknowledgments or Declarations) and reference list are exempt, except sentences that mention the journal, a DOI, review, acceptance, indexing or archiving of the work itself, or open with a label such as "Reviewer:". A published review's own critique (after its first heading) is exempt too, except wording about the journal, peer review, a DOI, indexing, archiving, a publication decision or a named reviewer. Every line that mentions a DOI, Crossref or review is tagged for each of those kinds by whoever approves it: [every-article-doi] or [every-article-reviewed] if it says every article has one (it then fails while any article lacks one), [every-review-doi] if it says every published review has a DOI (it fails until each linked review has a registered DOI), or [not-universal-doi] or [not-universal-reviewed] if it does not. A line that mentions a DOI or Crossref is also tagged [own-doi] if it says the article it is shown with has a DOI (it then fails on or next to any article whose DOI is not registered), or [not-own-doi] if it does not. Add a line only after checking that the statement is true, and remove lines the site no longer uses.
- **DOIs:** a DOI under our prefix must be registered. After a DOI resolves, add it to `REGISTERED_ARTICLE_DOIS` keyed by its page, for example `{"articles/<slug>/index.html": ["10.84068/<suffix>"]}`; that page and its PDF may show only their own DOIs, plus other publishers' DOIs and, in their reference list, the registered DOI of another article in this journal. Put the journal's own DOI, once it resolves, in `REGISTERED_JOURNAL_DOI`. Any page may show the journal's own DOI.
- **ISSN:** when one is assigned, set `ISSN` in the tests and update every page that says none is assigned yet.
- **Images:** every image needs a sidecar `.txt` beside it that lists every line of text in the image and its sha256. Use a new file name for a new share image so social sites don't keep showing the old one.
- **Masthead:** add a person to `MASTHEAD` (name and ORCID iD) only after they agree in writing to serve as editor or board member; board cards, JSON-LD editors and publishers, and ORCID iDs outside articles must match it. Add co-authors and named reviewers to `CONTRIBUTORS` only after they agree in writing to be named. Anyone named with a degree or as "Dr." in the journal's own wording must be in one of the two lists. Give a masthead person a specialty (in a byline, role line, card or JSON-LD) only after adding it to `MASTHEAD_SPECIALTIES` once they confirm it.
- **What the checks can't read:** SVG files, animated images, `data:` URIs and images, frames or scripts loaded from other sites fail the checks. Publish a PNG with a sidecar instead. Other publishers' DOIs belong in an article's body or References, not its header or metadata.
- **Scope:** the checks catch an honest edit that overstates the journal. They are not a defense against someone who sets out to hide a claim; anyone who can do that can also edit the tests, so review every change to `tests/`.

## DOI registration workflow

1. Prepare the metadata and verify each canonical landing page. Until the journal has an ISSN, use a distinct journal-title DOI in addition to the article DOI and include that journal-title DOI in article deposits. See [Crossref's ISSN and title DOI guidance](https://www.crossref.org/documentation/schema-library/markup-guide-metadata-segments/issn-isbn/).
2. Register through the publisher’s secure process. Wait for successful processing and verify that every DOI resolves to its intended canonical landing page. A receipt for an uploaded file or an active membership is not proof of registration.
3. Display the verified DOI in the visible citation, machine-readable metadata, and corresponding PDF. Re-run both Crossref and Scholar readiness checks. Registration does not change review status, ISSN status, or inclusion in an index.

Keep Crossref account roles, credential setup, and billing details out of this public repository.

## Auggie apps launcher release smoke

On a candidate checkout, serve the root with `python3 -m http.server 18862 --bind 127.0.0.1`, then run `node scripts/smoke_launcher.mjs` using an installed Playwright. `PLAYWRIGHT_MODULE` can point to an existing installation and `CHROMIUM_PATH` to an installed Chromium/Chrome. The smoke checks desktop and two phone widths, the five journal navigation surfaces, approved product URLs, the circular 44 px trigger, focus and tap behavior, and a no-JavaScript fallback.

After an approved GitHub Pages release, rerun with `JOURNAL_URL=https://auggie-health-inc.github.io/` and `SCREENSHOT_DIR=<private output folder>`. Record the successful Pages revision and capture the actual production page with the launcher open at 1440 px and 390 px. Browser screenshots from the local candidate are previews, not evidence of deployment. Do not regenerate article PDFs or change research content as part of a launcher-only release.

### Auggie services launcher registry
`auggie-apps.v2.json` is the shared public destination list. The nine-dot
button identifies the launcher; the list uses three columns by default and
can wrap or scroll to additional rows. The registry controls the destination
inventory, not an app’s styling. Do not add private routes, login tokens, or
unreviewed public links. Keep approved local fallback links and the client’s
exact-destination validation; no app should need the network to show its menu.
When adding a verified public service, update the v2 registry and regenerate
or update the consuming apps’ reviewed fallbacks. The v1 feed is a compatibility
snapshot for older clients and must not gain a tenth entry.
