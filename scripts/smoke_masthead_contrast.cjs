'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const pw = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const axePath = process.env.AXE_PATH || require.resolve('axe-core/axe.min.js');
const base = 'https://journal-contrast.example';
const routes = ['/', '/about.html', '/aims-and-scope.html', '/editorial-policy.html',
  '/author-guidelines.html', '/articles/deterministic-clinical-simulation-llm-narration/'];
const contentTypes = {html:'text/html', css:'text/css', js:'text/javascript', svg:'image/svg+xml', png:'image/png'};
(async()=>{
 const misses = [];
 for (const engine of ['chromium','webkit']) {
  const browser = await pw[engine].launch();
  try {
   for (const width of [390,1280]) {
    const page = await browser.newPage({viewport:{width,height:850}});
    try {
     await page.route('**/*', async route=>{
      const url = new URL(route.request().url());
      if (url.origin !== base) return route.abort();
      const file = '.' + url.pathname + (url.pathname.endsWith('/') ? 'index.html' : '');
      try {
       const body = await fs.readFile(file);
       return route.fulfill({body,contentType:contentTypes[file.split('.').at(-1)] ?? 'application/octet-stream'});
      } catch (e) {
       if (e.code !== 'ENOENT') throw e;
       return route.fulfill({status:404,body:''});
      }
     });
     for (const route of routes) {
      assert.equal((await page.goto(base+route)).status(),200);
      const badge = page.locator('.journal-release');
      assert.equal(await badge.count(),1);
      await badge.waitFor({state:'visible'});
      assert.match(await badge.locator('time').getAttribute('datetime'),/^\d{4}-/);
      assert.match(await badge.getByRole('link').getAttribute('href'),/\/commits\/main\/$/);
      await page.addScriptTag({path:axePath});
      const results = await page.evaluate(async()=> (await window.axe.run({runOnly:['color-contrast']})).violations
        .flatMap(v=>v.nodes.map(n=>n.target.join(' '))));
      if (results.length) misses.push({engine,width,route,results});
      if (route==='/'&&process.env.SHOTS_DIR) {
       await page.locator('header.site').screenshot({path:path.join(process.env.SHOTS_DIR,`${engine}-${width}.png`)});
      }
     }
    } finally { await page.close(); }
   }
  } finally {await browser.close();}
 }
 assert.deepEqual(misses,[]);
 console.log('24 standalone page/viewport/browser checks: axe color-contrast reported zero violations.');
})().catch(error=>{console.error(error);process.exitCode=1;});
