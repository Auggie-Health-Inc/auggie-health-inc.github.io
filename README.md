# augmented-intelligence
Augmented Intelligence — open-access scholarly journal published by Auggie Health Inc. Static site. Crossref membership is active (publisher DOI prefix 10.84068). The [journal DOI](https://doi.org/10.84068/augintell) and [inaugural article DOI](https://doi.org/10.84068/augintell.2026.001) are registered. No ISSN has been assigned.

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

## Auggie apps launcher release smoke

On a candidate checkout, serve the root with `python3 -m http.server 18862 --bind 127.0.0.1`, then run `node scripts/smoke_launcher.mjs` using an installed Playwright. `PLAYWRIGHT_MODULE` can point to an existing installation and `CHROMIUM_PATH` to an installed Chromium/Chrome. The smoke checks desktop and two phone widths, the five journal navigation surfaces, approved product URLs, the circular 44 px trigger, focus and tap behavior, and a no-JavaScript fallback.

After an approved GitHub Pages release, rerun with `JOURNAL_URL=https://auggie-health-inc.github.io/` and `SCREENSHOT_DIR=<private output folder>`. Record the successful Pages revision and capture the actual production page with the launcher open at 1440 px and 390 px. Browser screenshots from the local candidate are previews, not evidence of deployment. Do not regenerate article PDFs or change research content as part of a launcher-only release.

### Auggie services launcher registry
`auggie-apps.v2.json` is the shared public destination list. The nine-dot
button identifies the launcher; the list uses three columns by default and
can wrap or scroll to additional rows. The registry controls the destination
inventory, not an app’s styling. Do not add private routes, login tokens, or
unreviewed public links. To add an app, add one entry here, in any position:
the shared menu sorts the names and has no size limit, and every site with the
shared menu reads this file live. `show_current` decides whether the menu marks
the app you are in (`true`) or hides it (`false`). A site that cannot read the
file, or finds an entry that breaks the rules, keeps its built-in copy. The
rules are in Auggie-Strategy `brand/web/shell-pilot/MENU.md`. The v1 feed is a compatibility
snapshot for older clients and must not gain a tenth entry.
