import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
const require = createRequire(import.meta.url);
const {relativePublication} = require('../assets/journal-release.js');
const pw = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const origin = 'https://auggie-health-inc.github.io';
const now = Date.UTC(2026,11,24,2,0,0);
for (const [seconds, text] of [[0,'just now'],[59,'just now'],[60,'1 minute ago'],[180,'3 minutes ago'],
  [3599,'59 minutes ago'],[3600,'1 hour ago'],[86400,'1 day ago'],[172800,'2 days ago'],
  [604799,'6 days ago'],[604800,'1 week ago'],[31536000,'1 year ago'],[63072000,'2 years ago']]) {
  assert.equal(relativePublication(now-seconds*1000,now),text);
}
const paths = ['/','/about.html','/aims-and-scope.html','/editorial-policy.html','/author-guidelines.html',
  '/articles/deterministic-clinical-simulation-llm-narration/'];
const type = { html:'text/html', css:'text/css', js:'application/javascript', mjs:'application/javascript', json:'application/json' };
const engine = process.env.PLAYWRIGHT_BROWSER || 'chromium';
const browser = await pw[engine].launch();
try {
  for (const width of [320,390,1440]) {
    const page = await browser.newPage({viewport:{width,height:800}});
    if (!process.env.LIVE) {
      await page.clock.setFixedTime(now);
      await page.route(origin+'/**', async route => {
        const pathname = new URL(route.request().url()).pathname;
        if (route.request().method() === 'HEAD') {
          return route.fulfill({status:200,headers:{'Last-Modified':'Thu, 24 Dec 2026 01:56:55 GMT'}});
        }
        const path = '.'+pathname+(pathname.endsWith('/')?'index.html':'');
        const body = await readFile(path);
        await route.fulfill({body,contentType:type[path.split('.').at(-1)]});
      });
      await page.route('https://api.github.com/**', route => {
        const url = route.request().url();
        const json = url.endsWith('/statuses') ? [{state:'success',environment_url:origin+'/',created_at:'2026-12-24T01:57:00Z'}]
          : [{id:1,environment:'github-pages'}];
        return route.fulfill({json,headers:{'Access-Control-Allow-Origin':'*'}});
      });
    }
    for (const path of paths) {
      assert.equal((await page.goto(origin+path)).status(),200);
      if (!path.startsWith('/articles/')) {
        // Shared Auggie bar: the receipt check sets the title and corrects the
        // exact UTC time inside the changelog dialog.
        const time = page.locator('auggie-bar time[data-auggie="last-pub"][title]');
        await time.waitFor({timeout:12000});
        assert.match(await time.textContent(), /^Last pub (just now|\d+ (seconds?|minutes?|hours?|days?|weeks?|years?) ago)$/);
        assert.match(await time.getAttribute('datetime'), /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/);
        assert.equal(await time.getAttribute('title'),await time.getAttribute('datetime'));
        assert.equal(await page.locator('auggie-bar [data-auggie="version"]').textContent(), `v${process.env.JOURNAL_VERSION || '1.1.0'}`);
        const box = await page.locator('[data-auggie="bar"]').boundingBox();
        assert.ok(box.y === 0 && box.height <= 72 && box.x+box.width <= width+1,JSON.stringify({path,width,box}));
        if (!process.env.LIVE) {
          assert.equal(await time.textContent(),'Last pub 3 minutes ago');
          assert.match(await page.locator('auggie-bar dialog.au-release').textContent(), /2026-12-24 01:57 UTC/);
        }
      } else {
      const badge = page.locator('.journal-release');
      await badge.getByText('Last pub', {exact:true}).waitFor({timeout:12000});
      const time = badge.locator('time');
      assert.match(await time.textContent(), /^(just now|\d+ (minutes?|hours?|days?|weeks?|years?) ago)$/);
      assert.match(await time.getAttribute('datetime'), /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/);
      assert.equal(await time.getAttribute('title'),await time.getAttribute('datetime'));
      assert.equal(await badge.getByRole('link',{name:`Version ${process.env.ARTICLE_VERSION || '1.0.9'} changelog`}).count(),1);
      const box = await badge.boundingBox();
      assert.ok(box.y < 250 && box.x >= 0 && box.x+box.width <= width+1,JSON.stringify({path,width,box}));
      if (!process.env.LIVE) assert.equal(await time.textContent(),'3 minutes ago');
      }
      if (path==='/' || path==='/about.html') {
        const journal = page.locator('main a[href="https://doi.org/10.84068/augintell"]').first();
        assert.ok(await journal.isVisible(), 'Journal DOI not visible');
      }
      if (path.startsWith('/articles/')) {
        const cite = page.locator('#cite');
        const article = cite.locator('a[href="https://doi.org/10.84068/augintell.2026.001"]');
        assert.ok(await article.isVisible(), 'Article DOI not visible');
        assert.match(await cite.locator('pre.cite').textContent(), /https:\/\/doi\.org\/10\.84068\/augintell\.2026\.001$/);
        const box = await article.boundingBox();
        assert.ok(box.x >= 0 && box.x+box.width <= width+1, JSON.stringify({path,width,box}));
        assert.match(await page.locator('.article-footer').textContent(), /Not yet peer reviewed/);
      }
    }
    if (!process.env.LIVE) {
      await page.route('https://api.github.com/**', route => route.abort());
      await page.goto(origin+'/');
      // No receipt: keep the precisely dated prior verified publication.
      const prior = page.locator('auggie-bar time[data-auggie="last-pub"]');
      const record = JSON.parse(await readFile('./scripts/auggie-shell/release.json', 'utf8'));
      assert.equal(await prior.getAttribute('datetime'), new Date(record.publishedAt).toISOString());
      assert.equal(await prior.getAttribute('title'),null);
      assert.match(await page.locator('auggie-bar dialog.au-release').textContent(), new RegExp(`Last verified publication ${new Date(record.publishedAt).toISOString().slice(0,16).replace('T',' ')} UTC`));
      await page.goto(origin+'/articles/deterministic-clinical-simulation-llm-narration/');
      assert.equal(await page.getByText('Previous verified pub',{exact:true}).isVisible(),true);
      assert.equal(await page.locator('.journal-release time').getAttribute('datetime'),'2026-12-14T01:54:29Z');
    }
    await page.close();
  }
  console.log(`${engine}: 18 route/width checks plus relative-age boundaries`);
} finally { await browser.close(); }
