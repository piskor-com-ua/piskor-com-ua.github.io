// Verify complementary Roboto glyphs remain available without delaying first render.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');

module.exports = async function checkShencFonts(browser, origin) {
  const route = '/portfolio/2020/shenc-park-yavoriv/';
  const url = origin + route;
  const results = [];
  for (const javaScriptEnabled of [true, false]) {
    const context = await browser.newContext({ javaScriptEnabled });
    try {
      const page = await context.newPage();
      const requests = [];
      page.on('request', request => {
        if (request.resourceType() === 'font' && request.url().includes('roboto-')) requests.push(request.url());
      });
      await page.goto(url, { waitUntil: 'load' });
      const counts = await page.evaluate(async () => Promise.all(['300', '400'].map(async weight =>
        (await document.fonts.load(weight + ' 20px Roboto', 'Ґ')).length)));
      assert.deepEqual(counts, [1, 1], 'Both original complementary faces must resolve');
      assert.equal(requests.length, 2, 'Both complementary font files must remain fetchable');
      results.push({ javaScriptEnabled, complementaryWeights: counts.length, fallbackRequests: requests.length });
    } finally {
      await context.close();
    }
  }
  const context = await browser.newContext();
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  try {
    let intercepted = false;
    await context.route('**/assets/responsive/piskor-logo.webp**', async request => {
      intercepted = true;
      await gate;
      await request.continue();
    });
    const page = await context.newPage();
    const earlyFonts = [];
    page.on('request', request => {
      if (request.resourceType() === 'font' && request.url().includes('roboto-')) earlyFonts.push(request.url());
    });
    await page.goto(url, { waitUntil: 'domcontentloaded' });
    assert.ok(intercepted, 'Hold the load event while exercising early input');
    const fallback = page.locator('style[data-shenc-deferred-fonts]');
    assert.equal(await fallback.getAttribute('media'), 'not all');
    const coverage = JSON.parse(execFileSync(process.env.PYTHON || 'python3', ['-c',
      "import json;from fontTools.ttLib import TTFont;print(json.dumps(sorted(TTFont('_site/assets/fonts/roboto-light-subset.woff2').getBestCmap())))"
    ], { encoding: 'utf8' }));
    const missingPageGlyphs = await page.evaluate(coverage => {
      const available = new Set(coverage);
      const ranges = {};
      for (const sheet of document.styleSheets) {
        for (const rule of sheet.cssRules) {
          if (rule.type !== CSSRule.FONT_FACE_RULE || !rule.style.src.includes('data:font/woff2')) continue;
          ranges[rule.style.fontWeight] = [...rule.style.unicodeRange.matchAll(/U\+([0-9A-F]+)(?:-([0-9A-F]+))?/gi)]
            .map(([, first, last]) => [parseInt(first, 16), parseInt(last || first, 16)]);
        }
      }
      const missing = new Set();
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const node = walker.currentNode, element = node.parentElement;
        if (!element || !node.textContent.trim()) continue;
        const style = getComputedStyle(element);
        if (style.display === 'none' || style.visibility === 'hidden' || !style.fontFamily.toLowerCase().includes('roboto')) continue;
        const text = style.textTransform === 'uppercase' ? node.textContent.toUpperCase() : node.textContent;
        const weight = Number(style.fontWeight) >= 350 ? '400' : '300';
        for (const character of text) {
          const code = character.codePointAt(0);
          if (code > 32 && available.has(code) && !(ranges[weight] || []).some(([start, end]) => code >= start && code <= end)) {
            missing.add(`${weight}:U+${code.toString(16)}`);
          }
        }
      }
      return [...missing];
    }, coverage);
    assert.deepEqual(missingPageGlyphs, [], 'All visible supported page glyphs must be in the immediate fonts');
    const beforeInput = await page.evaluate(async () => (await document.fonts.load('300 20px Roboto', 'Ґ')).length);
    assert.equal(beforeInput, 0, 'Non-page glyphs should not start an early fallback request');
    assert.deepEqual(earlyFonts, [], 'Original supplemental faces must not start before load or input');
    await page.keyboard.press('Tab');
    assert.equal(await fallback.getAttribute('media'), 'all', 'Early keyboard input must activate complementary fonts');
    const count = await page.evaluate(async () => (await document.fonts.load('300 20px Roboto', 'Ґ')).length);
    assert.equal(count, 1, 'Complementary characters must resolve after early input');
    release();
    await page.waitForLoadState('load');
    results.push({ earlyKeyboardBeforeLoad: true, complementaryWeight300: count });
  } finally {
    release();
    await context.close();
  }
  return results;
};
