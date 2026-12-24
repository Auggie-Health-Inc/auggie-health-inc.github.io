'use strict';

function relativePublication(published, now) {
  const age = Math.max(0, Math.floor((now - published) / 1000));
  if (age < 60) return 'just now';
  for (const [seconds, unit] of [[31536000, 'year'], [604800, 'week'], [86400, 'day'], [3600, 'hour'], [60, 'minute']]) {
    if (age >= seconds) {
      const count = Math.floor(age / seconds);
      return `${count} ${unit}${count === 1 ? '' : 's'} ago`;
    }
  }
}

async function updateJournalPublication() {
  // Shared Auggie bar: <time data-auggie="last-pub"> plus the exact time in
  // the changelog dialog. Older pages: .journal-release-time.
  const shell = document.querySelector('time[data-auggie="last-pub"]');
  const status = shell ? null : document.querySelector('.journal-release-time');
  const label = status?.querySelector('span');
  const time = shell || status?.querySelector('time');
  if (!time || (!shell && !label) || location.origin !== 'https://auggie-health-inc.github.io') return;
  const options = { credentials: 'omit', referrerPolicy: 'no-referrer', signal: AbortSignal.timeout(4500) };
  const repo = 'https://api.github.com/repos/Auggie-Health-Inc/auggie-health-inc.github.io';
  try {
    const [page, listing] = await Promise.all([
      fetch(location.pathname, { ...options, method: 'HEAD' }),
      fetch(`${repo}/deployments?environment=github-pages&per_page=3`, options),
    ]);
    if (!page.ok || !listing.ok) return;
    const pageTime = Date.parse(page.headers.get('Last-Modified'));
    if (!Number.isFinite(pageTime)) return;
    const deployments = await listing.json();
    for (const deployment of deployments) {
      if (deployment.environment !== 'github-pages' || !Number.isSafeInteger(deployment.id)) continue;
      const response = await fetch(`${repo}/deployments/${deployment.id}/statuses`, options);
      if (!response.ok) continue;
      const statuses = await response.json();
      const receipt = statuses.find(item => item.state === 'success' && item.environment_url === location.origin + '/');
      if (!receipt) continue;
      const published = Date.parse(receipt.created_at);
      // Match the served Pages generation, not an unrelated newer deployment.
      if (!Number.isFinite(published) || Math.abs(published - pageTime) > 90000 ||
          published < Date.parse(time.dateTime) || published > Date.now()) continue;
      const exact = new Date(published).toISOString();
      time.dateTime = exact;
      time.title = exact;
      if (shell) {
        // The bar module refreshes the label from dateTime; also correct the
        // exact UTC line inside the changelog dialog.
        const dialogTime = document.querySelector('auggie-bar dialog.au-release time');
        if (dialogTime) {
          dialogTime.dateTime = exact;
          dialogTime.textContent = `${exact.slice(0, 10)} ${exact.slice(11, 16)} UTC`;
        }
        time.textContent = `Last pub ${relativePublication(published, Date.now())}`;
        return;
      }
      label.textContent = 'Last pub ';
      const render = () => { time.textContent = relativePublication(published, Date.now()); };
      render();
      setInterval(render, 15000);
      return;
    }
  } catch {
    // Keep the precisely dated prior verified publication instead of guessing.
  }
}

if (typeof document !== 'undefined') updateJournalPublication();
if (typeof module !== 'undefined') module.exports = { relativePublication };
