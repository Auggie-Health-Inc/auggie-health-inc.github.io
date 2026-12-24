// Record the Journal's real publish time from the GitHub Pages deployment
// receipt (the newest deployment whose status is success for the Pages URL).
// Run after a Pages release, then `node scripts/auggie-shell/apply.mjs`.
// The bar's Last pub always comes from release.json, never a typed date.
//   node scripts/auggie-shell/record_release.mjs           write release.json
//   node scripts/auggie-shell/record_release.mjs --check   fail if a newer receipt exists
import {readFileSync, writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = 'https://api.github.com/repos/Auggie-Health-Inc/auggie-health-inc.github.io';
const PAGES = 'https://auggie-health-inc.github.io/';
const get = async path => {
  const res = await fetch(REPO + path, {headers: {accept: 'application/vnd.github+json'}, signal: AbortSignal.timeout(15000)});
  if (!res.ok) throw new Error(`GitHub ${res.status} for ${path}`);
  return res.json();
};

export async function latestReceipt() {
  for (const d of await get('/deployments?environment=github-pages&per_page=10')) {
    const ok = (await get(`/deployments/${d.id}/statuses`)).find(s => s.state === 'success' && s.environment_url === PAGES);
    if (ok) return {publishedAt: new Date(ok.created_at).toISOString().replace('.000Z', 'Z'), deploymentId: d.id, sha: d.sha,
      source: `${REPO}/deployments/${d.id}/statuses`};
  }
  throw new Error('no successful github-pages deployment found');
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const receipt = await latestReceipt();
  const file = join(HERE, 'release.json');
  if (process.argv.includes('--check')) {
    const current = JSON.parse(readFileSync(file, 'utf8'));
    if (Date.parse(current.publishedAt) < Date.parse(receipt.publishedAt)) {
      console.error(`release.json ${current.publishedAt} is older than the newest Pages receipt ${receipt.publishedAt}`);
      process.exit(1);
    }
    console.log(`release.json is current (${current.publishedAt})`);
  } else {
    writeFileSync(file, JSON.stringify(receipt, null, 2) + '\n');
    console.log(`recorded ${receipt.publishedAt} from deployment ${receipt.deploymentId}`);
  }
}
