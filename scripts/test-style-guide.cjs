'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const { compare, measure } = require('./check-style-guide.cjs');

test('legacy discrepancies cannot move to a new route, grow or silently survive a fix', () => {
  const issues = { '390 square button': 1 };
  const existing = [{ routes: ['/en/'], issues }];
  assert.deepEqual(compare([{ url: '/en/', issues }], existing), []);
  assert.equal(compare([{ url: '/en/', issues: {} }], existing)[0].count, 0);
  assert.equal(compare([{ url: '/en/', issues: { '390 square button': 2 } }], existing)[0].count, 2);
  assert.equal(compare([{ url: '/new/', issues }], existing)[0].previous, 0);
  assert.throws(() => compare([], existing.concat(existing)), /Duplicate/);
});

test('class-independent button check and responsive CSS detect actual changes', async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    const checks = [{ id: 'action', selector: '.cta', required: 'all', styles: {fontSize: ['13px', '12px']} }];
    await page.setContent(`
      <style>
        .cta {font-size: 13px; border-bottom: 1px solid green}
        button {background: #16232a; border-radius: 30px}
        @media(max-width: 700px) {.cta {font-size:12px}}
      </style>
      <a href="/" class="cta">Home ↗</a><button>Open</button>`);
    assert.deepEqual((await page.evaluate(measure, { checks })).issues, {});
    await page.setViewportSize({width: 390, height: 844});
    assert.deepEqual((await page.evaluate(measure, { checks, mobile: true })).issues, {});
    await page.addStyleTag({content: 'button {border-radius:0} .cta {font-size:17px}'});
    const { issues } = await page.evaluate(measure, { checks, mobile: true });
    assert.equal(issues['action fontSize=17px'], 1);
    assert.equal(Object.keys(issues).filter(key => key.startsWith('square ')).length, 1);
  } finally {
    await browser.close();
  }
});
