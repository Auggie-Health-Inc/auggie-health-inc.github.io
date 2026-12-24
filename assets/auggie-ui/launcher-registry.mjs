// The server-rendered anchors are a complete, reviewed fallback. A remote
// response adds no unreviewed URL, widens no audience, and never replaces DOM.
export function validateRegistry(registry, approved) {
  if (registry?.version !== 2 || registry.columns !== 3 ||
      !Array.isArray(registry.apps) || approved.size === 0 ||
      registry.apps.length !== approved.size) return null;
  const seen = new Set();
  for (const app of registry.apps) {
    const expected = approved.get(app?.id);
    if (!expected || seen.has(app.id) || app.audience !== 'public' ||
        app.label !== expected.label || app.url !== expected.url ||
        typeof app.icon !== 'string' || !/^[a-z]+(?:-[a-z]+)*$/.test(app.icon)) return null;
    seen.add(app.id);
  }
  return registry.apps;
}

export async function hydrateLauncher(bar, launcher, fetchRegistry = fetch) {
  const path = bar.dataset.appRegistry;
  // Root-relative path guarantees the same registry on deeply nested routes.
  if (!launcher || path !== '/auggie-apps.v2.json') return;
  launcher.dataset.source = 'fallback';
  const anchors = new Map([...launcher.querySelectorAll('a[data-app-id]')].map(a => [a.dataset.appId, a]));
  const approved = new Map([...anchors].map(([id,a]) => [id, {
    url: a.getAttribute('href'), label: a.querySelector('strong')?.textContent.trim(),
  }]));
  if ([...approved.values()].some(app => !app.url?.startsWith('https://') || !app.label)) return;
  try {
    const response = await fetchRegistry(path, {credentials:'omit', redirect:'error'});
    if (!response.ok) return;
    const registry = validateRegistry(await response.json(), approved);
    if (!registry || !bar.isConnected) return;
    for (const app of registry) {
      const a = anchors.get(app.id);
      a.setAttribute('href', app.url);
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
    }
    launcher.dataset.source = 'registry';
  } catch {
    // Network, parse and validation failures leave the native disclosure usable.
  }
}
