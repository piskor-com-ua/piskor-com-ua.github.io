'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const registry = require('../docs/style-registry.json');

// Run in the page. Inspect computed styles after Liquid, pruning, hydration and the cascade.
function measure({ checks, home, mobile }) {
  const issues = {};
  function flag(key) { issues[key] = (issues[key] || 0) + 1; }

  for (const { id, selector, styles, required } of checks) {
    const pseudo = selector.match(/::(?:before|after)$/)?.[0];
    const nodes = document.querySelectorAll(pseudo ? selector.slice(0, -pseudo.length) : selector);
    if (required === 'all' || (home && required === 'home')) {
      if (!nodes.length) throw Error('Missing style reference: ' + selector);
    }
    for (const node of nodes) {
      const css = getComputedStyle(node, pseudo);
      for (const [property, value] of Object.entries(styles)) {
        const expected = Array.isArray(value) ? value[mobile ? 1 : 0] : value;
        let actual = property.startsWith('--') ? css.getPropertyValue(property).trim() : css[property];
        if (actual === undefined && !['equalColumns', 'minTarget'].includes(property)) {
          throw Error('Unknown style property: ' + property);
        }
        if (property === 'minHeight' && parseFloat(actual) >= parseFloat(expected)) continue;
        if (property === 'fontFamily') actual = actual.split(',')[0].trim().replace(/["']/g, '');
        if (property === 'equalColumns') {
          // A grid inside content-visibility:auto can report an empty track
          // list until laid out. Measure it before comparing resolved widths.
          node.getBoundingClientRect();
          const columns = css.gridTemplateColumns;
          const tracks = columns.split(' ').map(parseFloat);
          actual = Math.max(...tracks) - Math.min(...tracks) < 1 ? tracks.length : columns;
        }
        if (property === 'minTarget') {
          const box = node.getBoundingClientRect();
          if (!box.height || !box.width || Math.min(box.height, box.width) >= expected) continue;
          actual = Math.floor(Math.min(box.height, box.width));
        }
        if (actual !== expected) flag(id + ' ' + property + '=' + actual);
      }
    }
  }

  // Include controls with unfamiliar names. Image cards, skip links and single underlines
  // are not filled or framed action buttons.
  for (const node of document.querySelectorAll('button,a[href],input[type=submit],input[type=button],[role=button],label[for]')) {
    if (node.matches('.skip,.house-skip,[data-gallery],.portfolio-card,.engineering-project-link')) continue;
    const css = getComputedStyle(node);
    if (!node.getClientRects().length || css.visibility === 'hidden') continue;
    const corners = ['TopLeft', 'TopRight', 'BottomLeft', 'BottomRight'];
    if (corners.every(c => parseFloat(css['border' + c + 'Radius']) > 0)) continue;
    const filled = css.backgroundColor !== 'rgba(0, 0, 0, 0)' || css.backgroundImage !== 'none';
    const framed = ['Top', 'Right', 'Bottom', 'Left'].every(side => parseFloat(css['border' + side + 'Width']) > 0);
    if (!filled && !framed) continue;
    const name = node.classList[0] || node.parentElement.classList[0] || node.localName;
    flag('square ' + name + ' ' + css.backgroundColor + ' ' + css.borderRadius);
  }
  return { issues, language: document.documentElement.lang };
}

function compare(observed, legacy) {
  const limits = new Map();
  for (const { routes, issues } of legacy) {
    for (const url of routes) {
      assert(!limits.has(url), 'Duplicate historical route: ' + url);
      limits.set(url, issues);
    }
  }
  const changes = [];
  for (const { url, issues } of observed) {
    const known = limits.get(url) || {};
    for (const key of new Set([...Object.keys(known), ...Object.keys(issues)])) {
      const count = issues[key] || 0;
      const previous = known[key] || 0;
      if (count !== previous) changes.push({ url, key, previous, count });
    }
    limits.delete(url);
  }
  for (const url of limits.keys()) changes.push({ url, key: 'retired route' });
  return changes;
}

// Probe the layout without changing the visitor's saved consent decision.
function checkShell({ mobile, home }) {
  const issues = {};
  const rect = element => element.getBoundingClientRect();
  if (document.documentElement.scrollWidth > innerWidth) issues['horizontal overflow'] = 1;
  const header = document.querySelector('header.header');
  const nav = header.querySelector('.nav');
  const links = [...nav.querySelectorAll('a')];
  const lang = document.documentElement.lang;
  const base = lang === 'en' ? '/en/' : '/';
  const expected = [(home ? '' : base) + '#our-approach', (home ? '' : base) + '#design-process',
    base + 'portfolio/', document.querySelector('.error-footer') ? base + '#contact' : '#contact'];
  if (document.querySelector('.site-toggle,.menu-button,#mobile-menu,.site-close') ||
      links.length !== 4 || links.some((a, i) => a.getAttribute('href') !== expected[i] ||
        rect(a).height < 44 || rect(a).top !== rect(links[0]).top || a.scrollWidth > a.clientWidth + 1)) {
    issues['four visible localized links'] = 1;
  }
  const boxes = [...header.querySelectorAll('.logo,.nav,.language,.header-call')].map(rect);
  if (boxes.length !== 4 || boxes.some((a, i) => !a.width || a.left < 0 || a.right > innerWidth ||
      boxes.slice(i+1).some(b => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top))) {
    issues['header clipping or overlap'] = 1;
  }
  if (header.querySelector('.language a[aria-current="page"]')?.lang !== lang ||
      getComputedStyle(nav, '::before').backgroundImage === 'none' ||
      (mobile && rect(header.querySelector('.header-call')).width < 44)) {
    issues['header controls'] = 1;
  }
  const preferences = document.querySelector('.analytics-preferences');
  const footer = document.querySelector('footer');
  if (!preferences || !footer) return { ...issues, 'missing footer controls': 1 };
  const hidden = preferences.hidden;
  try {
    preferences.hidden = false;
    const box = rect(preferences);
    if (box.top < rect(footer).bottom - 1 || box.height < 44 || box.right > innerWidth || box.left < 0) {
      issues['overlapping or clipped preferences'] = 1;
    }
  } finally {
    preferences.hidden = hidden;
  }
  return issues;
}

async function checkStyles(browser, origin) {
  const checks = Object.entries(registry.components).flatMap(([id, item]) =>
    (item.checks || []).map((rule, i) => ({ id: id + '/' + i, ...rule })));
  const { pages } = JSON.parse(fs.readFileSync('_site/agent-markdown/routes.json', 'utf8'));
  const routes = new Set(pages.map(p => p.url));
  assert.equal(routes.size, pages.length);
  for (const url of ['/', '/en/', '/404.html', '/404.html?lang=en']) assert(routes.has(url), url);
  for (const { url, language } of pages) {
    assert.equal(new URL(url, origin).origin, origin);
    if (url.startsWith('/404.html')) continue;
    const pair = language === 'uk' ? '/en' + url : url.slice(3);
    assert(routes.has(pair), 'Missing language pair: ' + url);
  }

  const context = await browser.newContext({ reducedMotion: 'reduce' });
  const observed = [];
  const queue = [...pages];
  const screenshots = 'output/browser/style';
  fs.mkdirSync(screenshots, { recursive: true });
  try {
    // Avoid third-party traffic and keep analytics disabled.
    await context.route('**/*', route => {
      const request = route.request();
      const local = new URL(request.url()).origin === origin;
      if (!local || request.resourceType() === 'media') return route.abort();
      // Complete the local image read even if Chromium cancels a speculative preload.
      if (request.resourceType() === 'image') {
        return route.fetch({ maxRetries: 2 }).then(response => route.fulfill({ response }));
      }
      return route.continue();
    });
    async function worker() {
      const page = await context.newPage();
      while (queue.length) {
        const { url, language } = queue.shift();
        const home = url === '/' || url === '/en/';
        const issues = {};
        for (const width of [1440, 390]) {
          await page.setViewportSize({ width, height: width === 390 ? 844 : 930 });
          const response = await page.goto(origin + url);
          assert.equal(response.status(), 200, url);
          await page.evaluate(() => document.fonts.ready);
          const result = await page.evaluate(measure, { checks, home, mobile: width === 390 });
          assert.equal(result.language, language, url);
          Object.assign(result.issues, await page.evaluate(checkShell, { home, mobile: width === 390 }));
          for (const [key, count] of Object.entries(result.issues)) issues[width + ' ' + key] = count;
          if (home) {
            await page.screenshot({ path: screenshots + '/home-' + language + '-' + width + '.png' });
          }
        }
        observed.push({ url, issues });
      }
    }
    await Promise.all([worker(), worker(), worker()]);
  } finally {
    // Let in-flight image handlers finish before closing their API responses.
    await context.unrouteAll({ behavior: 'wait' });
    await context.close();
  }
  observed.sort((a, b) => a.url.localeCompare(b.url));
  const changes = compare(observed, require('../docs/style-legacy.json'));
  const report = { widths: [1440, 390], checks, observed, changes };
  fs.writeFileSync(screenshots + '/report.json', JSON.stringify(report, null, 2) + '\n');
  console.log('Style guide: ' + pages.length + ' routes × 2 viewports, ' + changes.length + ' changes');
  if (changes.length) {
    console.error(changes.slice(0, 8));
    throw Error('Review output/browser/style/report.json. Fix new violations and retire resolved legacy entries.');
  }
}
module.exports = { checkStyles, compare, measure };
