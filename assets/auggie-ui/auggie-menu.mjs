// <auggie-menu>: the one Auggie apps menu (the "3x3"), agent-board #177.
//
// This single file is the whole component: the rules for the app list, the
// sorting, the icons, the markup and the browser behaviour. It has no imports,
// so a site can bundle it, serve it, or run it in node to render the menu at
// build time. Sites do not write their own menu; they set the --au-menu-*
// variables described in MENU.md.
//
// The app list is data, never code. Browsers read it live from LIST_URL. When
// it cannot be read or breaks any rule below, the built-in copy stays.

export const LIST_URL = 'https://auggie-health-inc.github.io/auggie-apps.v2.json';
export const HERE_LABEL = "You're here";
const MAX_BYTES = 65536;
const TIMEOUT_MS = 15000; // slow phones; the built-in list shows meanwhile

// Icon ids a list entry may use. Names only travel in the list; the drawings
// live here. A new app can pick any of these. An id this copy does not know
// yet is shown with the plain "app" icon.
export const ICONS = Object.freeze({
  app: '<rect x="4" y="4" width="16" height="16" rx="4"/><path d="M9 12h6m-3-3v6"/>',
  // Forge's approved gauntlet and hammer mark, the same drawing as on Forge itself.
  anvil: '<g data-forge-mark="gauntlet-hammer" stroke-width="1.5"><path d="M2.5 10.5h4.8m-4.8 3h4.2m7.3-3h3m-3.2 3H17m-14.5-3v3"/><path d="M17 7l1.5-1.5h2L22 7v10l-1.5 1.5h-2L17 17Z"/><path d="M7 11.5V9.8l1.5-1.3H12l2 2v4l-2 3 .7 3.5H6l.9-3.5-1.6-3.2a1.3 1.3 0 0 1 2.1-1.4L9 14.5h2.2v-3H7Zm.1 6.3H12M9.5 8.7v2.5"/></g>',
  'book-open': '<path d="M12 6a7 7 0 0 0-5-2H3v14h4a7 7 0 0 1 5 2 7 7 0 0 1 5-2h4V4h-4a7 7 0 0 0-5 2Zm0 0v14"/>',
  calendar: '<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M4 10h16M8 3v4m8-4v4"/>',
  chart: '<path d="M4 4v16h16M8 16v-4m4 4V8m4 8v-6"/>',
  chat: '<path d="M14 14h-4l-4 3v-3H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2Z"/><path d="M20 8a2 2 0 0 1 1 1.7V16a2 2 0 0 1-2 2h-1v3l-4-3h-3"/>',
  clipboard: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4a3 3 0 0 1 6 0v2H9V4Zm0 7h6m-6 4h4"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/>',
  cube: '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z"/><path d="m4 7.5 8 4.5 8-4.5M12 12v9"/>',
  dice: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8.5 8.5h.01m7 0h.01M12 12h.01m-3.52 3.5h.01m7 0h.01" stroke-width="2.7"/>',
  flask: '<path d="M9 3h6m-5 0v6l-5 8.5A2 2 0 0 0 6.8 21h10.4a2 2 0 0 0 1.8-3.5L14 9V3M8 15h8"/><circle cx="11" cy="17.8" r=".5" fill="currentColor"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c5 5 5 13 0 18-5-5-5-13 0-18Z"/>',
  headphones: '<path d="M4 15v-3a8 8 0 0 1 16 0v3"/><path d="M4 15a2 2 0 0 1 2-2h1v7H6a2 2 0 0 1-2-2v-3Zm16 0a2 2 0 0 0-2-2h-1v7h1a2 2 0 0 0 2-2v-3Z"/>',
  'heart-pulse': '<path d="M20.8 5.8a4.8 4.8 0 0 0-6.8 0L12 8l-2-2.2a4.8 4.8 0 0 0-6.8 6.8L12 21l8.8-8.4a4.8 4.8 0 0 0 0-6.8Z"/><path d="M7 12h2.5l1.4-2.5 2 5 1.5-2.5H17"/>',
  house: '<path d="m3 10 9-7 9 7M5 9v12h14V9M10 21v-6h4v6"/>',
  notebook: '<path d="M12 4H6a2 2 0 0 0-2 2v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-6M8 4v16M15.5 3l1.3 3.2L20 7.5l-3.2 1.3-1.3 3.2-1.3-3.2L11 7.5l3.2-1.3 1.3-3.2Z"/>',
  people: '<circle cx="9" cy="8" r="3.5"/><path d="M3 20a6 6 0 0 1 12 0M15.5 4.8a3.5 3.5 0 0 1 0 6.4M18 14.5a6 6 0 0 1 3 5.5"/>',
  share: '<circle cx="6" cy="12" r="2.5"/><circle cx="17" cy="6" r="2.5"/><circle cx="17" cy="18" r="2.5"/><path d="m8.2 10.8 6.6-3.6m-6.6 6 6.6 3.6"/>',
  sigma: '<path d="M18 7V4H6l7 8-7 8h12v-3"/>',
  suitcase: '<rect x="3" y="8" width="18" height="12" rx="2"/><path d="M9 8V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v3M3 13h18"/>',
});

// Built-in copy of the list. Written by build_menu.mjs from
// ../fixtures/launcher-v2.json; do not edit between the markers.
/* built-in:start */
export const BUILT_IN = {
 "version": 2,
 "columns": 3,
 "show_current": true,
 "apps": [
  {
   "id": "buddy",
   "label": "Buddy",
   "description": "Study with your own notes",
   "icon": "chat",
   "url": "https://auggiehealth.us/",
   "audience": "public"
  },
  {
   "id": "epiphany",
   "label": "Epiphany",
   "description": "Study notes for iOS",
   "icon": "notebook",
   "url": "https://apps.apple.com/us/app/auggie-epiphany/id6743134418",
   "audience": "public"
  },
  {
   "id": "forge",
   "label": "Forge",
   "description": "Hand stabilization research",
   "icon": "anvil",
   "url": "https://forge.auggiehealth.info/",
   "audience": "public"
  },
  {
   "id": "healer",
   "label": "Healer",
   "description": "Explore clinical tools",
   "icon": "heart-pulse",
   "url": "https://healer.auggiehealth.info/",
   "audience": "public"
  },
  {
   "id": "home",
   "label": "Home",
   "description": "Household sign-in",
   "icon": "house",
   "url": "https://home.auggiehealth.info/",
   "audience": "public"
  },
  {
   "id": "journal",
   "label": "Journal",
   "description": "Read Augmented Intelligence",
   "icon": "book-open",
   "url": "https://auggie-health-inc.github.io/",
   "audience": "public"
  },
  {
   "id": "labs",
   "label": "Labs",
   "description": "Explore and run studies",
   "icon": "flask",
   "url": "https://labs.auggiehealth.info/",
   "audience": "public"
  },
  {
   "id": "listen",
   "label": "Listen",
   "description": "Audio learning",
   "icon": "headphones",
   "url": "https://listen.auggiehealth.info/",
   "audience": "public"
  },
  {
   "id": "lumen",
   "label": "Lumen",
   "description": "3D anatomy",
   "icon": "cube",
   "url": "https://lumen.auggiehealth.info/",
   "audience": "public"
  },
  {
   "id": "oddsball",
   "label": "Oddsball",
   "description": "Explore evidence and odds",
   "icon": "dice",
   "url": "https://oddsball.club/",
   "audience": "public"
  },
  {
   "id": "pilgrim",
   "label": "Pilgrim",
   "description": "Sacred places",
   "icon": "compass",
   "url": "https://pilgrim.auggiehealth.info/",
   "audience": "public"
  }
 ]
};
/* built-in:end */

// ---------------------------------------------------------------- the rules

// A link must be https, carry no user, port, query or fragment, and point at
// the front page (or one plain folder) of an Auggie host. Epiphany has no site
// of its own, so an App Store page of an auggie-* app is allowed too.
const HOSTS = /^(?:[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?\.auggiehealth\.info|auggiehealth\.us|auggie-health-inc\.github\.io|oddsball\.club)$/;
const LINK = /^https:\/\/([a-z0-9.-]+)(\/[A-Za-z0-9\/-]*)$/;
const APP_STORE = /^\/us\/app\/auggie-[a-z0-9-]+\/id[0-9]+$/;
export function approvedUrl(value) {
  if (typeof value !== 'string' || value.length > 200) return false;
  const m = LINK.exec(value);
  if (!m) return false;
  if (m[1] === 'apps.apple.com') return APP_STORE.test(m[2]);
  return HOSTS.test(m[1]) && /^\/(?:[a-z0-9-]+\/)?$/.test(m[2]);
}

// Plain text only: letters, numbers, spaces and everyday punctuation.
const NAME = /^[\p{L}\p{N}](?:[\p{L}\p{M}\p{N} .,'’&+()!?-]*[\p{L}\p{M}\p{N}.)!?+])?$/u;
export function plainText(value, max) {
  return typeof value === 'string' && value.length <= max && NAME.test(value);
}

// Sort key: case and accents do not matter.
export function sortKey(label) {
  return label.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase();
}
export function sortApps(apps) {
  const order = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  return [...apps].sort((a, b) => order(sortKey(a.label), sortKey(b.label)) || order(a.id, b.id));
}

// Returns {apps, showCurrent} with the apps sorted, or null when anything in
// the list breaks a rule. One bad entry refuses the whole list, so a mistake
// can never half-apply. There is no limit on the number of apps.
export function checkList(value) {
  if (!value || typeof value !== 'object' || value.version !== 2 || !Array.isArray(value.apps) || !value.apps.length) return null;
  if (value.show_current !== undefined && typeof value.show_current !== 'boolean') return null;
  const ids = new Set(), names = new Set(), apps = [];
  for (const a of value.apps) {
    if (!a || typeof a !== 'object' || a.audience !== 'public') return null;
    if (typeof a.id !== 'string' || !/^[a-z][a-z0-9-]{0,31}$/.test(a.id) || ids.has(a.id)) return null;
    if (!plainText(a.label, 36) || names.has(sortKey(a.label)) || !approvedUrl(a.url)) return null;
    if (typeof a.icon !== 'string' || !/^[a-z]+(?:-[a-z]+)*$/.test(a.icon)) return null;
    if (a.description !== undefined && !plainText(a.description, 60)) return null;
    ids.add(a.id); names.add(sortKey(a.label));
    apps.push({id: a.id, label: a.label, url: a.url, description: a.description ?? '',
      icon: Object.hasOwn(ICONS, a.icon) ? a.icon : 'app'});
  }
  return {apps: sortApps(apps), showCurrent: value.show_current !== false};
}

function need(list) {
  const checked = checkList(list);
  if (!checked) throw new Error('the Auggie app list breaks a rule (see checkList)');
  return checked;
}

// --------------------------------------------------------------- the markup

const CHARS = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'};
const text = value => String(value).replace(/[&<>"']/g, c => CHARS[c]);

export function iconSvg(id) {
  return '<svg class="au-menu-icon" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false" fill="none" '
    + `stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">${ICONS[id] ?? ICONS.app}</svg>`;
}

// The tiles. The app you are in keeps its place in the alphabet: it is marked
// "You're here", has aria-current="page" and is not a link. show_current:false
// in the list hides it on every site.
export function renderItems(list = BUILT_IN, {current = ''} = {}) {
  const {apps, showCurrent} = need(list);
  return apps.filter(a => showCurrent || a.id !== current).map(a => {
    const here = a.id === current;
    const body = `${iconSvg(a.icon)}<span class="au-menu-copy"><strong class="au-menu-name">${text(a.label)}</strong>`
      + (a.description ? `<span class="au-menu-description">${text(a.description)}</span>` : '')
      + (here ? `<span class="au-menu-here">${text(HERE_LABEL)}</span>` : '') + '</span>';
    return here
      ? `<li><span class="au-menu-item" data-app-id="${a.id}" aria-current="page">${body}</span></li>`
      : `<li><a class="au-menu-item" data-app-id="${a.id}" href="${text(a.url)}" target="_blank" rel="noopener noreferrer">${body}</a></li>`;
  }).join('');
}

// Footer line "Part of Auggie": every other app, same list, same order.
export function renderServices(list = BUILT_IN, {current = ''} = {}) {
  return need(list).apps.filter(a => a.id !== current)
    .map(a => `<li><a href="${text(a.url)}" data-app-id="${a.id}">${text(a.label)}</a></li>`).join('');
}

const DOTS = [5, 12, 19].flatMap(x => [5, 12, 19].map(y => `<circle cx="${x}" cy="${y}" r="1.5"/>`)).join('');
export function renderMenuInner(list = BUILT_IN, {current = ''} = {}) {
  return '<details class="au-launcher" data-auggie="launcher"><summary role="button" aria-label="Auggie apps">'
    + `<svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">${DOTS}</svg></summary>`
    + `<nav class="au-launcher-menu" aria-label="Auggie apps"><ul class="au-menu-list" role="list">${renderItems(list, {current})}</ul></nav></details>`;
}

// The full element. Works with JavaScript off: <details> opens it, the links
// are real links. `current` is this site's id in the list.
export function renderMenu(list = BUILT_IN, {current = ''} = {}) {
  if (current && !/^[a-z][a-z0-9-]{0,31}$/.test(current)) throw new Error(`bad app id: ${current}`);
  return `<auggie-menu data-current="${current}">${renderMenuInner(list, {current})}</auggie-menu>`;
}

// -------------------------------------------------------------- the browser

// Reads the live list. Sends no cookies and no referrer. Returns the raw list
// only when it passes checkList, otherwise null (never throws).
export async function fetchList(url = LIST_URL, fetchImpl = globalThis.fetch) {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), TIMEOUT_MS);
  try {
    const res = await fetchImpl(url, {credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error', signal: stop.signal});
    if (!res.ok || Number(res.headers?.get?.('content-length')) > MAX_BYTES) return null;
    const body = await res.text();
    if (body.length > MAX_BYTES) return null;
    const list = JSON.parse(body);
    return checkList(list) ? list : null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

// One request per page and address, however many menus the page has. A site may serve
// its own copy at a root path (data-list="/auggie-apps.v2.json"); any other
// address is ignored.
const reads = new Map();
export function liveList(path) {
  const url = /^\/[A-Za-z0-9._\/-]*$/.test(path ?? '') && !path.startsWith('//') ? path : LIST_URL;
  if (!reads.has(url)) reads.set(url, fetchList(url));
  return reads.get(url);
}

// Swap the tiles in place, keeping keyboard focus and scroll position. The same
// list changes nothing, and a tile being pressed is never pulled out from under
// the finger (that would lose the tap): the swap waits until it is released.
export function showItems(ul, html) {
  const next = document.createElement('template');
  next.innerHTML = html;
  if (next.innerHTML === ul.innerHTML) return;
  if (ul.matches(':active')) { setTimeout(showItems, 200, ul, html); return; }
  const box = ul.closest('.au-launcher-menu') ?? ul;
  const top = box.scrollTop;
  const focused = ul.contains(document.activeElement) ? document.activeElement.dataset.appId : null;
  ul.innerHTML = html;
  box.scrollTop = top;
  if (focused) (ul.querySelector(`a[data-app-id="${focused}"]`) ?? ul.querySelector('a'))?.focus({preventScroll: true});
}

// Escape, click outside and focus leaving close the menu; ArrowDown on the
// button opens it on the first app. Returns a function that removes the
// page-level listener.
export function menuBehaviour(details) {
  const button = details.querySelector('summary');
  // role=button hides the open state a <summary> normally announces.
  const expanded = () => button.setAttribute('aria-expanded', String(details.open));
  expanded();
  details.addEventListener('toggle', expanded);
  const close = () => { details.open = false; expanded(); }; // toggle fires late
  details.addEventListener('keydown', e => {
    if (e.key === 'Escape' && details.open) { close(); button.focus(); e.stopPropagation(); }
  });
  details.addEventListener('focusout', e => {
    if (e.relatedTarget && !details.contains(e.relatedTarget)) close();
  });
  button.addEventListener('keydown', e => {
    if (e.key !== 'ArrowDown') return;
    e.preventDefault(); details.open = true;
    details.querySelector('.au-launcher-menu a')?.focus();
  });
  const outside = e => { if (details.open && !details.contains(e.target)) close(); };
  document.addEventListener('click', outside);
  return () => document.removeEventListener('click', outside);
}

export function defineAuggieMenu() {
  if (typeof customElements === 'undefined' || customElements.get('auggie-menu')) return;
  customElements.define('auggie-menu', class extends HTMLElement {
    connectedCallback() {
      const current = this.dataset.current ?? '';
      if (!this.querySelector('details')) this.innerHTML = renderMenuInner(BUILT_IN, {current});
      this._off = menuBehaviour(this.querySelector('details'));
      this.dataset.source = 'built-in';
      void liveList(this.dataset.list).then(list => {
        if (!list || !this.isConnected) return;
        showItems(this.querySelector('.au-menu-list'), renderItems(list, {current}));
        // The shared footer lists the same services, so it follows along.
        for (const ul of document.querySelectorAll('.au-footer-services')) showItems(ul, renderServices(list, {current}));
        this.dataset.source = 'live';
      });
    }
    disconnectedCallback() { this._off?.(); }
  });
}
defineAuggieMenu();
