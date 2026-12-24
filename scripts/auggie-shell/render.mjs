// Server-side renderers for the Auggie shell kit (agent-board #177).
//
// Every function returns a complete HTML string that works with JavaScript
// off and carries the data-auggie markers the conformance suite checks
// (auggie-ui-conformance C1-C4, C11-C13). auggie-ui.v1.mjs only upgrades this
// markup; it never builds a widget from nothing. Pure functions, no DOM, so
// they run in node, at build time, or in a server template.
import {ageLabel} from './age.mjs';

export {ageLabel};

const ESC = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'};
export function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ESC[ch]);
}

// Only https links, same-page fragments, root-relative paths and plain mailto
// links are rendered as hrefs. Anything else (javascript:, data:, protocol-relative) is refused.
export function safeHref(value) {
  const href = String(value ?? '');
  if (/^https:\/\/[^\s"'<>]+$/i.test(href)) return href;
  if (/^#[\w-]*$/.test(href)) return href;
  // mailto with an address and an optional encoded query (report links).
  if (/^mailto:[\w.+-]+@[\w-]+(\.[\w-]+)+(\?[\w%=&.+-]*)?$/.test(href)) return href;
  if (/^\/(?!\/)[^\s"'<>]*$/.test(href)) return href;
  throw new Error(`unsafe href: ${href.slice(0, 60)}`);
}

// Guide links shown in every footer. The rendered copies on the Journal host
// are the user-facing targets (F-4, #180: no github.com links in product UI).
// They are not published yet; `source` is the master for staff.
export const GUIDES = Object.freeze({
  style: Object.freeze({
    label: 'Style guide',
    href: 'https://auggie-health-inc.github.io/guides/style/',
    source: 'https://github.com/Auggie-Health-Inc/Auggie-Strategy/blob/main/brand/web/style-guide.md',
  }),
  narration: Object.freeze({
    label: 'Narration guide',
    href: 'https://auggie-health-inc.github.io/guides/narration/',
    source: 'https://github.com/pulkitsinghal/project-firestarter/blob/master/addons/kokoro_warm/common/docs/NARRATION_CAPTION_STYLE_GUIDE.md',
  }),
});

const DOTS = [5, 12, 19].flatMap(x => [5, 12, 19].map(y => `<circle cx="${x}" cy="${y}" r="1.5"/>`)).join('');
const DEFAULT_MARK = '<path fill="currentColor" d="M3 4h8v16H3zm10 0h8v16h-8z"/>';

// Tile icons are reviewed build-time SVG markup (for example the Journal's
// existing launcher glyphs). Anything script-like is refused.
export function safeIcon(svg) {
  const markup = String(svg ?? '');
  if (!markup) return '';
  if (!/^<svg[\s>][\s\S]*<\/svg>$/.test(markup) || /<script|<foreignObject|\son\w+\s*=|javascript:|href\s*=/i.test(markup))
    throw new Error('unsafe icon markup');
  return markup;
}

export function renderLauncher(apps, {current} = {}) {
  if (!Array.isArray(apps) || apps.length === 0) throw new Error('launcher needs at least one app');
  const tiles = apps.map(app => {
    const here = app.id === current ? ' aria-current="page"' : '';
    const icon = safeIcon(app.iconSvg);
    const copy = app.description
      ? `<span class="au-app-copy"><strong>${esc(app.label)}</strong><span class="au-app-description">${esc(app.description)}</span></span>`
      : `<strong>${esc(app.label)}</strong>`;
    return `<a href="${esc(safeHref(app.url))}" data-app-id="${esc(app.id)}" target="_blank" rel="noopener noreferrer"${here}>${icon}${copy}</a>`;
  }).join('');
  return '<details class="au-launcher" data-auggie="launcher"><summary role="button" aria-label="Auggie apps">'
    + `<svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">${DOTS}</svg></summary>`
    + `<nav class="au-launcher-menu" aria-label="Auggie apps">${tiles}</nav></details>`;
}

function changelogDialog({id, version, published, entries, publishedLabel = 'Published'}) {
  const when = published
    ? `<p>${esc(publishedLabel)} <time datetime="${esc(published)}">${esc(utcLabel(published))}</time></p>`
    : '<p>Not published.</p>';
  const items = (entries ?? []).map(e => `<li>${esc(e)}</li>`).join('');
  return `<dialog class="au-release" id="${esc(id)}-dialog" aria-labelledby="${esc(id)}-title">`
    + `<div class="au-release-head"><strong id="${esc(id)}-title">What's new in ${esc(version)}</strong>`
    + '<form method="dialog"><button aria-label="Close">Close</button></form></div>'
    + `<div class="au-release-body">${when}${items ? `<ul>${items}</ul>` : ''}</div></dialog>`;
}

// Exact UTC time shown inside the changelog (C3 needs YYYY-MM-DD, HH:MM, UTC).
export function utcLabel(iso) {
  const t = Date.parse(iso);
  if (!Number.isFinite(t)) return 'Not published';
  const d = new Date(t).toISOString();
  return `${d.slice(0, 10)} ${d.slice(11, 16)} UTC`;
}

function versionPattern(version) {
  if (!/^v\d+\.\d+\.\d+$/.test(version ?? '')) throw new Error(`version must look like v1.2.3, got ${version}`);
  return version;
}

// <auggie-bar>: mark and name link to this product's own home (F-3, #179),
// version and Last pub under the name, one action slot (Sign in), launcher.
export function renderBar(opts) {
  const {
    product, name, home, version, published = null, now = Date.now(),
    changelog = [], apps, action = '', markSvg = DEFAULT_MARK, changelogHref = '#auggie-changelog',
    registryPath = null, publishedLabel = 'Published',
  } = opts;
  if (!product || !name) throw new Error('bar needs product and name');
  versionPattern(version);
  const isPublished = published && Number.isFinite(Date.parse(published)) && Date.parse(published) <= now;
  const age = isPublished
    ? `<time data-auggie="last-pub" datetime="${esc(new Date(Date.parse(published)).toISOString())}">${esc(ageLabel(published, now))}</time>`
    : '<span data-auggie="last-pub-pending">Not published</span>';
  const registry = registryPath ? ` data-app-registry="${esc(safeHref(registryPath))}"` : '';
  return `<auggie-bar data-product="${esc(product)}" data-release="${isPublished ? 'published' : 'preview'}"${registry}>`
    + '<header class="au-bar" data-auggie="bar"><div class="au-identity au-identity--stack">'
    + `<a class="au-home" data-auggie="home" href="${esc(safeHref(home))}">`
    + `<svg viewBox="0 0 24 24" aria-hidden="true" data-auggie="mark">${markSvg}</svg>`
    + `<span class="au-product" data-auggie="name">${esc(name)}</span></a>`
    + `<div class="au-meta"><a data-auggie-version-fallback href="${esc(safeHref(changelogHref))}">${esc(version)}</a>${age}</div></div>`
    + `<div class="au-actions">${action}${renderLauncher(apps, {current: product})}</div></header>`
    + changelogDialog({id: `au-${product}`, version, published: isPublished ? published : null, entries: changelog, publishedLabel})
    + '</auggie-bar>';
}

// <auggie-crumbs>: Product / Section / Page. The first item links to the
// product home, the last is the current page and is not a link. On phones the
// middle collapses into a native disclosure that works without JavaScript.
export function renderCrumbs({items, current}) {
  if (!Array.isArray(items) || items.length === 0 || !current) throw new Error('crumbs need items and current');
  const middle = items.slice(1);
  const first = `<li><a href="${esc(safeHref(items[0].href))}">${esc(items[0].label)}</a></li>`;
  const mids = middle.map(i => `<li class="au-crumb-middle"><a href="${esc(safeHref(i.href))}">${esc(i.label)}</a></li>`).join('');
  const collapse = middle.length
    ? '<li class="au-crumb-collapse"><details><summary aria-label="Show intermediate navigation">…</summary>'
      + middle.map(i => `<a href="${esc(safeHref(i.href))}">${esc(i.label)}</a>`).join('') + '</details></li>'
    : '';
  return '<auggie-crumbs><nav class="au-crumbs" aria-label="Breadcrumb" data-auggie="crumbs"><ol>'
    + first + mids + collapse + `<li aria-current="page">${esc(current)}</li></ol></nav></auggie-crumbs>`;
}

// "Last bug" line (F-2, #178). Pages are often static, so the line carries
// the report date, not a relative age that would go stale.
export function lastBugLabel(bug) {
  if (!bug) return 'No open bugs';
  const t = Date.parse(bug.date);
  if (!bug.title || !Number.isFinite(t)) throw new Error('last bug needs title and date');
  return `Last bug: ${bug.title} (reported ${new Date(t).toISOString().slice(0, 10)})`;
}

// <auggie-footer> (F-1, #184): version and changelog, Report a bug, Last bug,
// guides, status, privacy, terms and the other services as plain links.
export function renderFooter(opts) {
  const {
    product, name, version, reportUrl, lastBug = null, now = Date.now(), apps,
    statusUrl = null, privacyUrl = null, termsUrl = null, changelogHref = '#auggie-changelog',
    guides = GUIDES, changelog = null, published = null, publishedLabel = 'Published',
  } = opts;
  if (!product || !name) throw new Error('footer needs product and name');
  versionPattern(version);
  if (!reportUrl) throw new Error('footer needs a reportUrl (F-2)');
  const link = (marker, href, label) => `<a data-auggie="${marker}" href="${esc(safeHref(href))}">${esc(label)}</a>`;
  const bug = lastBug
    ? `<a data-auggie="last-bug" href="${esc(safeHref(lastBug.url))}">${esc(lastBugLabel(lastBug))}</a>`
    : `<span data-auggie="last-bug">${esc(lastBugLabel(null))}</span>`;
  const help = [
    link('changelog', changelogHref, `${version} changelog`),
    link('report-bug', reportUrl, 'Report a bug'),
    bug,
    link('style-guide', guides.style.href, guides.style.label),
    link('narration-guide', guides.narration.href, guides.narration.label),
    statusUrl && link('status-page', statusUrl, 'Status'),
    privacyUrl && link('privacy', privacyUrl, 'Privacy'),
    termsUrl && link('terms', termsUrl, 'Terms'),
  ].filter(Boolean).map(x => `<li>${x}</li>`).join('');
  const services = apps.filter(a => a.id !== product)
    .map(a => `<li><a href="${esc(safeHref(a.url))}" data-app-id="${esc(a.id)}">${esc(a.label)}</a></li>`).join('');
  // No-JavaScript changelog: the version links point here, so the history is
  // readable without the dialog (and the fragment always resolves).
  let history = '';
  if (Array.isArray(changelog) && /^#[\w-]+$/.test(changelogHref)) {
    const when = published && Number.isFinite(Date.parse(published))
      ? `<p>${esc(publishedLabel)} <time datetime="${esc(new Date(Date.parse(published)).toISOString())}">${esc(utcLabel(published))}</time></p>` : '';
    history = `<details class="au-footer-history" id="${esc(changelogHref.slice(1))}"><summary>What's new in ${esc(version)}</summary>`
      + `${when}<ul>${changelog.map(e => `<li>${esc(e)}</li>`).join('')}</ul></details>`;
  }
  return `<auggie-footer data-product="${esc(product)}"><footer class="au-footer" data-auggie="footer">`
    + `<p class="au-footer-name"><strong>${esc(name)}</strong> <span data-auggie="footer-version">${esc(version)}</span></p>`
    + `<nav aria-label="${esc(name)} help"><ul class="au-footer-links">${help}</ul></nav>`
    + `<nav aria-label="Other Auggie services"><p class="au-footer-label">Part of Auggie</p><ul class="au-footer-services">${services}</ul></nav>`
    + history + '</footer></auggie-footer>';
}

// Sign-in gates in use across Auggie (F-5, #181). Each adapter returns the
// sign-in, sign-out and switch-account targets for that gate. Authorization
// stays in each product; only entry and exit are shared.
export const GATES = Object.freeze(['oauth', 'cf-access', 'iap', 'email-code']);

function withReturn(path, returnTo) {
  if (!returnTo) return path;
  const sep = path.includes('?') ? '&' : '?';
  return `${path}${sep}return=${encodeURIComponent(returnTo)}`;
}

export function authUrls(gate, opts = {}) {
  const returnTo = opts.returnTo ? safeHref(opts.returnTo) : '';
  switch (gate) {
    case 'oauth': // in-app OAuth on the shared auggie-notes Google project
      return {
        signIn: safeHref(withReturn(opts.signInPath ?? '/api/auth/oauth/google/start', returnTo)),
        signOut: safeHref(opts.signOutPath ?? '/api/auth/logout'),
        switchAccount: safeHref(withReturn(opts.switchPath ?? '/api/auth/oauth/google/start?prompt=select_account', returnTo)),
        signOutMethod: opts.signOutMethod ?? 'post',
      };
    case 'cf-access': // Cloudflare Access: the edge signs in; this path signs out
      return {
        signIn: safeHref(returnTo || '/'),
        signOut: '/cdn-cgi/access/logout',
        switchAccount: '/cdn-cgi/access/logout',
        signOutMethod: 'get',
      };
    case 'iap': // Google Identity-Aware Proxy
      return {
        signIn: safeHref(returnTo || '/'),
        signOut: '/?gcp-iap-mode=CLEAR_LOGIN_COOKIE',
        switchAccount: '/?gcp-iap-mode=CLEAR_LOGIN_COOKIE',
        signOutMethod: 'get',
      };
    case 'email-code': // product page that mails a one-time code
      return {
        signIn: safeHref(withReturn(opts.signInPath ?? '/sign-in', returnTo)),
        signOut: safeHref(opts.signOutPath ?? '/sign-out'),
        switchAccount: safeHref(withReturn(opts.signInPath ?? '/sign-in', returnTo)),
        signOutMethod: opts.signOutMethod ?? 'post',
      };
    default:
      throw new Error(`unknown gate: ${gate}`);
  }
}

// <auggie-account>: goes in the bar's action slot. Signed out it is one
// Sign in link; signed in it is the account name, Switch account and Sign out
// in the same place on every product. POST sign-out is a plain form.
// SIGN_IN_STYLES: 'primary' (filled accent) or 'quiet' (outlined), for pages
// whose own main call to action already uses the filled style.
export const SIGN_IN_STYLES = Object.freeze({primary: 'au-primary', quiet: 'au-action-quiet'});

export function renderAccount({gate, user = null, accountHint = 'your Auggie Google account', style = 'primary', ...opts}) {
  const urls = authUrls(gate, opts);
  const klass = SIGN_IN_STYLES[style];
  if (!klass) throw new Error(`unknown sign-in style: ${style}`);
  if (!user) {
    return `<auggie-account data-gate="${esc(gate)}" data-state="signed-out">`
      + `<a class="${klass}" data-auggie="sign-in" href="${esc(urls.signIn)}" title="Use ${esc(accountHint)}">Sign in</a>`
      + '</auggie-account>';
  }
  const signOut = urls.signOutMethod === 'post'
    ? `<form method="post" action="${esc(urls.signOut)}"><button type="submit" data-auggie="sign-out">Sign out</button></form>`
    : `<a data-auggie="sign-out" href="${esc(urls.signOut)}">Sign out</a>`;
  return `<auggie-account data-gate="${esc(gate)}" data-state="signed-in"><details class="au-account">`
    + `<summary data-auggie="account">${esc(user.name ?? user.email)}</summary><div class="au-account-menu">`
    + (user.email ? `<p class="au-account-email">${esc(user.email)}</p>` : '')
    + `<a data-auggie="switch-account" href="${esc(urls.switchAccount)}">Switch account</a>${signOut}`
    + '</div></details></auggie-account>';
}

// Shared "you do not have access" block. Same words on every product.
export function renderNoAccess({product, name, gate, accountHint = 'your Auggie Google account', ...opts}) {
  const urls = authUrls(gate, opts);
  return `<section class="au-no-access" data-auggie="no-access" data-product="${esc(product)}">`
    + `<h1>You do not have access to ${esc(name)} yet</h1>`
    + `<p>You are signed in with an account that is not on the list for ${esc(name)}. Sign in with ${esc(accountHint)}, or ask the Auggie team for access.</p>`
    + `<p><a class="au-primary" data-auggie="switch-account" href="${esc(urls.switchAccount)}">Switch account</a></p></section>`;
}
