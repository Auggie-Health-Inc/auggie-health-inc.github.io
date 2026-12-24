// Playwright smoke for the candidate or the live Journal.
import { createRequire } from 'node:module';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
const require = createRequire(import.meta.url);
const playwright = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const browserName = process.env.PLAYWRIGHT_BROWSER || 'chromium';
const base = new URL(process.env.JOURNAL_URL || 'http://127.0.0.1:18862/');
const labels = ['Buddy', 'Epiphany', 'Forge', 'Healer', 'Home', 'Journal', 'Labs', 'Listen', 'Lumen', 'Oddsball', 'Pilgrim'];
const urls = [
  'https://auggiehealth.us/',
  'https://apps.apple.com/us/app/auggie-epiphany/id6743134418',
  'https://forge.auggiehealth.info/',
  'https://healer.auggiehealth.info/',
  'https://home.auggiehealth.info/',
  'https://auggie-health-inc.github.io/',
  'https://labs.auggiehealth.info/',
  'https://listen.auggiehealth.info/',
  'https://lumen.auggiehealth.info/',
  'https://oddsball.club/',
  'https://pilgrim.auggiehealth.info/',
];
// The Journal's own tile is marked You're here and is not a link.
const linked = urls.filter((url) => url !== 'https://auggie-health-inc.github.io/');
// The v1 feed is a frozen nine-tile snapshot for older clients.
const v1Ids = ['buddy', 'epiphany', 'forge', 'healer', 'home', 'journal', 'labs', 'lumen', 'oddsball'];
const manifestResponse = await fetch(new URL('/auggie-apps.v1.json', base), {
  headers: { Origin: "https://home.auggiehealth.info" },
});
assert.equal(manifestResponse.status, 200);
assert.match(manifestResponse.headers.get('content-type'), /^application\/json\b/i);
if (base.protocol === 'https:') {
  assert.equal(manifestResponse.headers.get('access-control-allow-origin'), '*');
}
const manifest = await manifestResponse.json();
assert.deepEqual(manifest, { version: 1, columns: 3, app_capacity: 9, apps:
  v1Ids.map((id, i) => ({
    id, label: labels[labels.findIndex((l) => l.toLowerCase() === id)],
    icon: ['chat', 'notebook', 'anvil', 'heart-pulse', 'house', 'book-open', 'flask', 'cube', 'dice'][i],
    url: urls[labels.findIndex((l) => l.toLowerCase() === id)], audience: 'public',
  })),
});
const browser = await playwright[browserName].launch({
  headless: true,
  ...(process.env.CHROMIUM_PATH && browserName === 'chromium'
    ? { executablePath: process.env.CHROMIUM_PATH } : {}),
});
try {
  for (const width of [1440, 390, 320]) {
    const page = await browser.newPage({
      viewport: { width, height: width > 600 ? 900 : 800 },
      hasTouch: width < 500,
    });
    for (const route of ['/', '/about.html', '/aims-and-scope.html',
      '/editorial-policy.html', '/author-guidelines.html']) {
      const res = await page.goto(new URL(route, base).href);
      assert.equal(res.status(), 200);
      const trigger = page.locator('summary[aria-label="Auggie apps"]');
      const panel = page.getByRole('navigation', { name: 'Auggie apps' });
      assert.equal(await trigger.count(), 1);
      assert.equal(await panel.isVisible(), false);
      assert.equal(await trigger.locator('circle').count(), 9);
      const button = await trigger.boundingBox();
      assert.ok(button.width >= 44 && button.height >= 44 && button.x > width * 0.65);
      assert.equal(await trigger.evaluate(el => getComputedStyle(el).borderRadius), '50%');
      await trigger.focus();
      await page.keyboard.press('Enter');
      assert.equal(await panel.isVisible(), true);
      assert.deepEqual(await panel.getByRole('link').evaluateAll(xs => xs.map(x => x.href)), linked);
      assert.deepEqual(await panel.locator('.au-menu-name').allTextContents(), labels);
      const here = panel.locator('[aria-current="page"]');
      assert.equal(await here.evaluate(el => el.tagName), 'SPAN');
      assert.match(await here.textContent(), /^Journal.*You're here$/);
      const icons = panel.locator('svg.au-menu-icon');
      assert.equal(await icons.count(), labels.length);
      const markup = await icons.evaluateAll(xs => xs.map(x => x.innerHTML));
      assert.equal(new Set(markup).size, labels.length);
      assert.deepEqual(await icons.evaluateAll(xs => xs.map(x => [x.getAttribute('aria-hidden'), x.getAttribute('focusable')])), Array(labels.length).fill(['true', 'false']));
      assert.equal(await panel.locator('a').nth(1).locator('.au-menu-description').textContent(), 'Study notes for iOS');
      assert.equal(await panel.getByRole('link', { name: 'Lumen 3D anatomy' }).count(), 1);
      const bounds = await panel.boundingBox();
      assert.ok(bounds.x >= 0 && bounds.x + bounds.width <= width);
      await page.keyboard.press(browserName === 'webkit' ? 'ArrowDown' : 'Tab');
      assert.equal(await page.evaluate(() => document.activeElement.href), urls[0]);
      await page.keyboard.press('Escape');
      assert.equal(await panel.isVisible(), false);
      assert.equal(await trigger.evaluate(el => el === document.activeElement), true);
      await page.keyboard.press('Space');
      assert.equal(await panel.isVisible(), true);
      await page.locator('main').click({ position: { x: 10, y: 5 } });
      assert.equal(await panel.isVisible(), false);
      if (width < 500) {
        await trigger.tap();
        assert.equal(await panel.isVisible(), true);
        await trigger.tap();
        assert.equal(await panel.isVisible(), false);
      }
      if (route === '/' && process.env.SCREENSHOT_DIR) {
        await trigger.click();
        assert.equal(await panel.isVisible(), true);
        await fs.mkdir(process.env.SCREENSHOT_DIR, { recursive: true });
        await page.screenshot({ path: `${process.env.SCREENSHOT_DIR}/journal-launcher-${width}.png` });
        await trigger.click();
        assert.equal(await panel.isVisible(), false);
      }
      assert.equal(await page.locator('.journal-masthead-meta').isVisible(), true);
    }
    await page.goto(base.href);
    await page.locator('summary[aria-label="Auggie apps"]').click();
    const menu = page.getByRole('navigation', { name: 'Auggie apps' });
    assert.equal(await menu.getByRole('link', { name: 'Forge Hand stabilization research' }).getAttribute('href'), urls[2]);
    const outside = menu.getByRole('link', { name: /Epiphany/ });
    assert.equal(await outside.getAttribute('target'), '_blank');
    assert.equal(await outside.getAttribute('rel'), 'noopener noreferrer');
    const oldForge = await fetch(new URL('/forge/', base));
    assert.equal(oldForge.status, 200);
    assert.match(await oldForge.text(), /content="0;url=https:\/\/forge\.auggiehealth\.info\/"/);
    await page.close();
    console.log(`Passed launcher ${browserName} smoke at ${width}px (5 routes)`);
  }
  const page = await browser.newPage({ javaScriptEnabled: false });
  await page.goto(base.href);
  await page.locator('summary[aria-label="Auggie apps"]').click();
  assert.equal(await page.getByRole('navigation', { name: 'Auggie apps' }).isVisible(), true);
  assert.deepEqual(await page.getByRole('navigation', { name: 'Auggie apps' }).getByRole('link').evaluateAll(xs => xs.map(x => x.href)), linked);
  console.log('Passed native no-JavaScript toggle with manifest-matched local links');
} finally {
  await browser.close();
}
