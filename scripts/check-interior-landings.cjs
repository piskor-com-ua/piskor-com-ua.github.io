const assert = require('node:assert/strict');

module.exports = async function checkInteriorLandings(browser, origin) {
  const results = [];
  for (const [width, height, deviceScaleFactor] of [[320, 568], [320, 640], [375, 667], [390, 700], [390, 844, 2], [412, 823, 1.75]]) {
    for (const route of ['/interior-design/', '/en/interior-design/']) {
      const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor, reducedMotion: 'reduce' });
      try {
        const page = await context.newPage();
        const label = `${route} ${width}×${height}`;
        assert.equal((await page.goto(origin + route)).status(), 200, label);
        const logo = await page.evaluate(() => {
          const preload = document.querySelector('link[data-interior-logo-preload]');
          const images = [...document.querySelectorAll('img[alt="PISKOR Architect"]')];
          return preload?.rel === 'preload' && preload.as === 'image' && preload.type === 'image/webp' &&
            preload.fetchPriority === 'low' && images.length === 2 &&
            images[0].currentSrc === preload.href && images.every(image =>
              image.closest('picture').querySelector('source[type="image/webp"]').srcset === preload.getAttribute('href')) &&
            performance.getEntriesByName(preload.href).length === 1;
        });
        assert.ok(logo, label + ': both logos must reuse one low-priority WebP preload');
        const banner = page.locator('.analytics-consent');
        await banner.waitFor({ state: 'visible' });
        const earlyBanner = await banner.evaluate(section => {
          const controller = document.querySelector('.interior-hero-copy script[data-consent-inline]');
          const cover = document.querySelector('[data-interior-hero]');
          return controller?.parentElement === section.parentElement &&
            Boolean(controller.compareDocumentPosition(cover) & Node.DOCUMENT_POSITION_FOLLOWING);
        });
        assert.ok(earlyBanner, label + ': consent must be initialized before loading the hero');
        await page.evaluate(() => document.fonts.ready);
        if (width === 412) {
          assert.deepEqual(await page.evaluate(() => performance.getEntriesByType('resource')
            .filter(r => r.name.includes('/assets/fonts/')).map(r => r.name)), [], label + ': extra Roboto request');
        }
        if (deviceScaleFactor) {
          const hero = await page.locator('[data-interior-hero]').evaluate(async image => {
            await image.decode();
            const bitmap = await createImageBitmap(await (await fetch(image.currentSrc)).blob());
            const cover = {
              width: bitmap.width,
              height: bitmap.height,
              inline: image.currentSrc.startsWith('data:image/avif;base64,'),
              enoughPixels: bitmap.width >= image.getBoundingClientRect().width * devicePixelRatio,
            };
            bitmap.close();
            return cover;
          });
          const expected = width === 412
            ? {width: 656, height: 492, inline: true, enoughPixels: true}
            : {width: 768, height: 576, inline: false, enoughPixels: true};
          assert.deepEqual(hero, expected, label + ': critical cover does not match this mobile profile');
        }
        const cta = page.locator('.interior-hero .interior-action');
        const accessible = await cta.evaluate(link => {
          const rect = link.getBoundingClientRect();
          if (rect.top < 0 || rect.bottom > innerHeight) return false;
          return [rect.top + 2, rect.bottom - 2].every(y =>
            [rect.left + 2, rect.right - 2].every(x => link.contains(document.elementFromPoint(x, y))));
        });
        assert.ok(accessible, label + ': the first-visit banner overlaps the primary action');
        await cta.click();
        assert.equal(new URL(page.url()).hash, '#contact', label);
        assert.equal(await page.evaluate(() => document.activeElement.id), 'contact', label);
        const contacts = await page.locator('#contact a').evaluateAll(links => links.map(link => {
          const rect = link.getBoundingClientRect();
          const x = rect.left + rect.width / 2;
          const y = rect.top + rect.height / 2;
          return {href: link.getAttribute('href'), clickable: link.contains(document.elementFromPoint(x, y))};
        }));
        assert.equal(contacts.length, 4, label);
        assert.ok(contacts.every(link => link.clickable), label + ': ' + JSON.stringify(contacts));
        await page.evaluate(() => {
          history.replaceState(history.state, '', location.pathname);
          window.scrollTo({ top: 0, behavior: 'instant' });
        });

        const details = banner.locator('.analytics-consent__details');
        await details.locator('summary').press('Enter');
        await details.getByRole('link').waitFor({ state: 'visible' });
        await details.locator('summary').press('Enter');
        await details.getByRole('link').waitFor({ state: 'hidden' });

        await banner.locator('[data-choice="rejected"]').click();
        await page.reload();
        await banner.waitFor({ state: 'hidden' });
        await page.locator('.analytics-preferences').waitFor({ state: 'visible' });
        results.push({ route, width, height, firstVisitAction: accessible, contacts });
      } finally {
        await context.close();
      }
    }
  }
  // Test both sides of the embedded candidate's pixel-density boundary.
  for (const route of ['/private-house-architecture/', '/en/private-house-architecture/']) {
    for (const [width, deviceScaleFactor, expectedWidth] of [[412, 1.75, 656], [390, 2, 768]]) {
      const context = await browser.newContext({viewport: {width, height: 823}, deviceScaleFactor});
      try {
        const page = await context.newPage();
        assert.equal((await page.goto(origin + route)).status(), 200);
        await page.locator('.analytics-consent').waitFor({state: 'visible'});
        const result = await page.locator('.house-hero figure img').evaluate(async image => {
          await image.decode();
          await document.fonts.ready;
          const logo = document.querySelector('link[data-house-logo-preload]');
          const resources = performance.getEntriesByType('resource');
          return {
            inline: image.currentSrc.startsWith('data:image/avif;base64,'),
            eager: image.loading === 'eager' && image.fetchPriority === 'high',
            selected768: /house-garden-day-768\.avif\?v=/.test(image.currentSrc),
            extraFonts: resources.filter(r => r.name.includes('/assets/fonts/')).length,
            smallCoverRequests: resources.filter(r => r.name.includes('house-garden-day-640.avif')).length,
            logoOnce: logo?.fetchPriority === 'low' && performance.getEntriesByName(logo.href).length === 1,
          };
        });
        assert.deepEqual(result, {inline: expectedWidth === 656, eager: true, selected768: expectedWidth === 768,
          extraFonts: 0, smallCoverRequests: 0, logoOnce: true}, route + ' width ' + width);
      } finally {
        await context.close();
      }
    }
  }
  return results;
};
