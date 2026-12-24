// Put the shared Auggie shell (bar, breadcrumbs, footer) on the Journal pages.
// The markup comes from the vendored kit renderers (render.mjs, see
// VENDOR.txt), so every widget works without JavaScript and carries the
// data-auggie markers the auggie-ui-conformance suite checks (C1 to C13).
//
//   node scripts/auggie-shell/apply.mjs          rewrite the shell regions
//   node scripts/auggie-shell/apply.mjs --check  fail if any page is stale
//
// First run on a page replaces <header class="site"> with marked regions and
// keeps the Journal's own masthead copy and page navigation below the bar.
// Later runs rewrite only the marked regions.
import {readFileSync, writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';
import {renderBar, renderCrumbs, renderFooter} from './render.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const read = rel => readFileSync(join(ROOT, rel), 'utf8');
const config = JSON.parse(read('scripts/auggie-shell/journal.json'));
const tiles = JSON.parse(read('scripts/auggie-shell/tiles.json'));
const registry = JSON.parse(read('auggie-apps.v2.json'));
// Last pub comes from the real Pages deployment receipt (record_release.mjs),
// never from a typed date.
const release = JSON.parse(read('scripts/auggie-shell/release.json'));
if (!Number.isFinite(Date.parse(release.publishedAt))) throw new Error('release.json has no publishedAt');
// Fixed render clock: the server text is a fallback and the kit module
// refreshes it in the browser, so builds stay reproducible.
const NOW = Date.parse(config.renderedAt);

const apps = registry.apps.map(app => {
  const t = tiles[app.id];
  if (!t) throw new Error(`no reviewed icon for launcher tile ${app.id}`);
  return {id: app.id, label: app.label, url: app.url, iconSvg: t.iconSvg, description: t.description};
});
const common = {product: 'journal', name: config.name, home: '/', version: config.version, apps, now: NOW};
const bar = renderBar({
  ...common, published: release.publishedAt, publishedLabel: 'Last verified publication',
  changelog: config.changelog, registryPath: '/auggie-apps.v2.json',
  action: '<a class="au-primary" data-auggie="primary" href="/#read">Read</a>',
});
const footer = renderFooter({
  ...common, reportUrl: '/report-a-bug.html', lastBug: config.lastBug,
  changelog: config.changelog, published: release.publishedAt, publishedLabel: 'Last verified publication',
  privacyUrl: null, termsUrl: null, statusUrl: null,
});

const region = (name, body) => `<!-- auggie-shell:${name} -->\n${body}\n<!-- /auggie-shell:${name} -->`;
const HEAD = '<link rel="stylesheet" href="/assets/auggie-ui/auggie-ui.v1.css">\n<link rel="stylesheet" href="/assets/journal-shell.css">\n<script type="module" src="/assets/auggie-ui/auggie-ui.v1.mjs"></script>';

function one(re, s, what) {
  const m = [...s.matchAll(re)];
  if (m.length !== 1) throw new Error(`${what}: expected one match, found ${m.length}`);
  return m[0];
}

export function apply(source, page) {
  let s = source;
  if (!s.includes('<!-- auggie-shell:bar -->')) {
    const header = one(/<header class="site">[\s\S]*?<\/header>/g, s, `${page.file} header`);
    const meta = one(/<div class="mast-meta">([\s\S]*?)<\/div>/g, header[0], 'mast-meta')[1].trim().replace(/<br>\s*/g, ' · ');
    const nav = one(/<nav class="pages">[\s\S]*?<\/nav>/g, header[0], 'nav.pages')[0];
    const masthead = `<div class="journal-masthead"><p class="journal-masthead-meta">${meta}</p>\n  ${nav}\n</div>`;
    s = s.slice(0, header.index) + region('bar', '') + '\n' + masthead + '\n' + region('crumbs', '') + s.slice(header.index + header[0].length);
    s = s.replace('<script src="/assets/auggie-apps.js" defer></script>\n', '');
    s = s.replace('<link rel="stylesheet" href="/assets/auggie-apps.css">\n', '');
    s = s.replace('</head>', region('head', '') + '\n</head>');
    s = s.replace(/<\/main>\s*<\/body>/, '</main>\n' + region('footer', '') + '\n</body>');
    if (!s.includes('<!-- auggie-shell:footer -->')) throw new Error(`${page.file}: no </main></body> to anchor the footer`);
  }
  const crumbs = page.crumb ? renderCrumbs({items: [{label: 'Journal', href: '/'}], current: page.crumb}) : '';
  const fill = (name, body) => {
    const re = new RegExp(`<!-- auggie-shell:${name} -->[\\s\\S]*?<!-- /auggie-shell:${name} -->`);
    one(new RegExp(re.source, 'g'), s, `${page.file} ${name} region`);
    s = s.replace(re, () => region(name, body));
  };
  fill('head', HEAD);
  fill('bar', bar);
  fill('crumbs', crumbs);
  fill('footer', footer);
  return s;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const check = process.argv.includes('--check');
  const stale = [];
  for (const page of config.pages) {
    const before = read(page.file);
    const after = apply(before, page);
    if (check) { if (after !== before) stale.push(page.file); }
    else writeFileSync(join(ROOT, page.file), after);
  }
  if (stale.length) { console.error(`stale shell regions: ${stale.join(', ')}`); process.exit(1); }
  console.log(`${check ? 'checked' : 'wrote'} ${config.pages.length} pages`);
}
