const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const { readFileSync, mkdirSync, writeFileSync } = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const checkCatalogRendering = require('./check-catalog-rendering.cjs');
const checkHomeRendering = require('./check-home-rendering.cjs');
const checkCompatibilityPages = require('./check-compatibility-pages.cjs');
const checkNativeFonts = require('./check-native-fonts.cjs');
const checkShencFonts = require('./check-shenc-fonts.cjs');
const checkEngineeringRendering = require('./check-engineering-rendering.cjs');
const checkInteriorLandings = require('./check-interior-landings.cjs');

(async () => {
  const server = spawn('python3', ['scripts/serve-benchmark.py', '_site', '--port', '0'],
    { stdio: ['ignore', 'pipe', 'inherit'] });
  let browser, page;
  mkdirSync('output/browser', { recursive: true });
  try {
    const port = await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(Error('Preview server did not start.')), 10000);
      const settle = (callback, value) => { clearTimeout(timer); callback(value); };
      server.once('error', error => settle(reject, error));
      server.once('exit', code => settle(reject, Error('Preview server exited: ' + code)));
      let announced = '';
      server.stdout.on('data', chunk => {
        announced += chunk;
        if (announced.includes('\n')) {
          const parsed = announced.trim();
          if (!/^\d+$/.test(parsed)) settle(reject, Error('Unexpected preview server port.'));
          else settle(resolve, parsed);
        }
      });
    });
    const origin = 'http://127.0.0.1:' + port;
    for (const route of ['/portfolio/2026/bedroom-lighting-automation/',
      '/en/portfolio/2026/bedroom-lighting-automation/', '/dyzajn-interyeru/', '/feed/']) {
      const response = await fetch(origin + route, { redirect: 'manual' });
      assert.equal(response.status, 404, route + ': retired route must remain unavailable');
    }
    browser = await chromium.launch({ headless: true });
    await require('./check-style-guide.cjs').checkStyles(browser, origin);
    await checkEngineeringRendering(browser, origin);
    const nativeFonts = await checkNativeFonts(browser, origin);
    const shencFonts = await checkShencFonts(browser, origin);
    const interiorLandings = await checkInteriorLandings(browser, origin);
    const homeRendering = await checkHomeRendering(browser, origin);
    await require('./check-home-automation.cjs')(browser, origin);
    const catalogRendering = await checkCatalogRendering(browser, origin);
    const compatibilityPages = await checkCompatibilityPages(browser, origin);
    for (const [prefix, width, javaScriptEnabled] of [['', 320, true], ['/en', 390, true], ['/en', 1440, false]]) {
      const archive = await browser.newPage({ viewport: { width, height: 900 }, javaScriptEnabled });
      try {
        const root = prefix + '/portfolio/';
        await archive.goto(origin + root + '2020/');
        const current = archive.locator('.catalog-years a[aria-current="page"]');
        assert.equal(await current.textContent(), '2020');
        if (javaScriptEnabled) {
          await archive.evaluate(() => document.fonts.ready);
          assert.ok(await current.evaluate(link => {
            const row = link.parentElement.getBoundingClientRect();
            const rect = link.getBoundingClientRect();
            return rect.left >= row.left && rect.right <= row.right;
          }), 'Current year must be visible in the scrolling row');
        }
        await archive.evaluate(() => window.scrollTo({ top: document.querySelector('.catalog-projects').offsetTop,
          behavior: 'instant' }));
        const panel = archive.locator('.catalog-navigation');
        assert.ok(await panel.evaluate(element => Math.abs(element.getBoundingClientRect().top) <= 1));
        assert.equal(await panel.locator('.catalog-topics a').count(), 4);
        assert.equal(await panel.locator('.catalog-topics a[href="' + prefix + '/engineering-automation/"]').count(), 1);
        assert.equal(await panel.locator('.catalog-years a[aria-current="page"]').textContent(), '2020');
        const next = archive.locator('.catalog-years a[href="' + root + '2025/"]');
        await next.focus();
        await Promise.all([archive.waitForURL(origin + root + '2025/'), next.press('Enter')]);
        assert.equal(await current.textContent(), '2025');
        assert.equal(await archive.locator('.catalog-year-group').getAttribute('id'), 'year-2025');
      } finally {
        await archive.close();
      }
    }
    const preloadChecks = [];
    for (const [route, width, deviceScaleFactor] of [
      ['/portfolio/', 390, 2], ['/en/portfolio/', 390, 2],
      ['/portfolio/2025/', 700, 2], ['/en/portfolio/2026/', 701, 1], ['/portfolio/', 1440, 2]
    ]) {
      const probeContext = await browser.newContext({ viewport: { width, height: 900 }, deviceScaleFactor });
      const probe = await probeContext.newPage();
      const requests = [];
      probe.on('request', request => requests.push(request.url()));
      await probe.goto(origin + route);
      await probe.locator('.portfolio-card-cover').first().evaluate(image => image.decode());
      const result = await probe.locator('.portfolio-card-cover').first().evaluate(image => ({
        src: image.currentSrc,
        entries: performance.getEntriesByName(image.currentSrc).map(entry => entry.initiatorType)
      }));
      assert.equal(requests.filter(url => url === result.src).length, 1, 'Cover fetched more than once: ' + route);
      assert.deepEqual(result.entries, [width <= 700 ? 'link' : 'img'], 'Preload must match picture selection');
      assert.ok(new URL(result.src).pathname.endsWith(width <= 700 ? '.avif' : '.webp'));
      preloadChecks.push({ route, width, deviceScaleFactor, ...result });
      await probeContext.close();
    }
    for (const route of ['/portfolio/', '/en/portfolio/']) {
      const compactCoverContext = await browser.newContext({
        viewport: { width: 412, height: 823 }, deviceScaleFactor: 1.75
      });
      try {
        const probe = await compactCoverContext.newPage();
        const requests = [];
        probe.on('request', request => requests.push(request.url()));
        await probe.goto(origin + route);
        const cover = probe.locator('.portfolio-card-cover').first();
        const delivery = await cover.evaluate(async image => {
          await image.decode();
          const { width, height } = image.getBoundingClientRect();
          const original = image.closest('picture').querySelector('source:not([data-portfolio-compact-cover])');
          return { inline: image.currentSrc.startsWith('data:image/avif;base64,'),
            width, height, naturalWidth: image.naturalWidth, naturalHeight: image.naturalHeight,
            originalMedia: original.media };
        });
        assert.equal(delivery.inline, route === '/en/portfolio/');
        const compactRequests = requests.filter(url => url.includes('/case-cover/catalog/compact/'));
        if (route === '/portfolio/') {
          const selected = await cover.evaluate(image => image.currentSrc);
          const hint = probe.locator('link[data-portfolio-compact-preload]');
          assert.equal(await hint.evaluate(link => link.href), selected);
          assert.equal(await hint.getAttribute('fetchpriority'), 'high');
          assert.deepEqual(compactRequests, [selected]);
          assert.deepEqual(await probe.evaluate(url =>
            performance.getEntriesByName(url).map(entry => entry.initiatorType), selected), ['link']);
        } else {
          assert.deepEqual(compactRequests, []);
        }
        const logo = probe.locator('.header .logo img');
        await logo.evaluate(image => image.decode());
        const src = await logo.evaluate(image => image.currentSrc);
        const preload = probe.locator('link[rel="preload"][data-portfolio-logo-preload]');
        if (route === '/portfolio/') {
          assert.ok(src.startsWith('data:image/webp;base64,'));
          assert.equal(await preload.count(), 0);
          assert.ok(!requests.some(url => /\/piskor-logo\.(webp|png)/.test(url)));
        } else {
          assert.match(src, /\/assets\/responsive\/piskor-logo\.webp\?v=[a-f0-9]{12}$/);
          assert.equal(await preload.evaluate(link => link.href), src);
          assert.equal(await preload.getAttribute('fetchpriority'), 'low');
          assert.deepEqual(requests.filter(url => /\/piskor-logo\.(webp|png)/.test(url)), [src]);
          assert.ok(!requests.some(url => url.includes('/favicon-32.png')));
        }
        assert.ok(Math.abs(delivery.width / delivery.height - 1.42) < 0.01);
        assert.equal(delivery.naturalWidth, 364);
        assert.ok(Math.abs(delivery.naturalWidth / delivery.naturalHeight - 1.42) < 0.01);
        assert.ok(!requests.some(url => url.includes('/vienna-classic-apartment/view-16-')));
        preloadChecks.push({ route, deviceScaleFactor: 1.75, ...delivery });
      } finally {
        await compactCoverContext.close();
      }
    }
    const mobileLcpChecks = [];
    const lcpRoutes = JSON.parse(readFileSync('scripts/mobile-si-target-routes.json'))
      .lcp_media_routes.filter(route => !['/portfolio/2026/bedroom-lighting-automation/', '/en/portfolio/2026/bedroom-lighting-automation/'].includes(route));
    for (const route of lcpRoutes) {
      const probeContext = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
      try {
        const probe = await probeContext.newPage();
        const requests = [];
        probe.on('request', request => requests.push(request.url()));
        await probe.goto(origin + route);
        const image = probe.locator('.project-cover img,.portfolio-card-cover').first();
        await image.evaluate(image => image.decode());
        const result = await image.evaluate(image => {
          const matches = element => !element.media || matchMedia(element.media).matches;
          const active = [...image.closest('picture').querySelectorAll('source[type="image/avif"]')].find(matches);
          return {
            source: image.currentSrc,
            candidates: active?.srcset.split(',').map(candidate =>
              new URL(candidate.trim().split(/\s+/)[0], location.href).href) || [],
            matchingPreload: [...document.querySelectorAll('link[rel="preload"][imagesrcset]')]
              .some(link => matches(link) && link.getAttribute('imagesrcset') === active?.getAttribute('srcset')),
            initiators: performance.getEntriesByName(image.currentSrc).map(entry => entry.initiatorType)
          };
        });
        const selectedPath = new URL(result.source).pathname;
        assert.ok(selectedPath.endsWith('.avif') && result.candidates.includes(result.source),
          route + ': selected AVIF must belong to the responsive candidate set');
        assert.equal(requests.filter(url => url === result.source).length, 1, route + ': LCP image should be fetched once');
        assert.ok(result.matchingPreload, route + ': mobile picture and responsive preload must match');
        assert.deepEqual(result.initiators, ['link'], route + ': mobile LCP candidate should come from its preload');
        mobileLcpChecks.push({ route, width: 390, deviceScaleFactor: 2, ...result });
      } finally {
        await probeContext.close();
      }
    }
    const densityProbeContext = await browser.newContext({ viewport: { width: 435, height: 844 }, deviceScaleFactor: 2 });
    try {
      const probe = await densityProbeContext.newPage();
      const route = '/en/portfolio/2020/shenc-park-yavoriv/';
      await probe.goto(origin + route);
      const image = probe.locator('.project-cover img').first();
      await image.evaluate(image => image.decode());
      const selected = await image.evaluate(image => image.currentSrc);
      assert.ok(new URL(selected).pathname.endsWith('-832.avif'), route + ': 832 px candidate should be selected at its DPR boundary');
      mobileLcpChecks.push({ route, width: 435, deviceScaleFactor: 2, source: selected, profileCandidateSelected: true });
    } finally {
      await densityProbeContext.close();
    }
    const context = await browser.newContext();
    const errors = [];
    page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    page.on('response', response => { if (response.status() >= 400) errors.push(response.status() + ' ' + response.url()); });
    const checkGrid = vm.runInThisContext('(' + readFileSync('scripts/check-portfolio-grid.js', 'utf8') + ')');
    const matrix = await checkGrid(page, origin);
    const sampleRoutes = JSON.parse(readFileSync('scripts/release-sample.json'));
    assert.equal(new Set(sampleRoutes).size, 10);
    for (const required of ['/', '/en/', '/portfolio/', '/en/portfolio/']) assert.ok(sampleRoutes.includes(required));
    const releaseSample = [];
    for (const route of sampleRoutes) {
      for (const width of [390, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        const response = await page.goto(origin + route);
        assert.equal(response.status(), 200, route);
        await page.locator('h1').waitFor();
        await page.evaluate(() => document.fonts.ready);
        assert.equal(await page.locator('html').getAttribute('lang'), route.startsWith('/en/') ? 'en' : 'uk');
        assert.match(await page.locator('meta[name="robots"]').getAttribute('content'), /^index,follow,max-image-preview:large$/);
        assert.ok(await page.locator('link[rel="canonical"]').getAttribute('href'));
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), route + ': overflow');
        const image = page.locator('.hero-picture img,.portfolio-card-cover,.project-cover img').first();
        if (await image.count()) await image.evaluate(image => image.decode());
        await page.screenshot({ path: 'output/browser/sample-' + sampleRoutes.indexOf(route) + '-' + width + '.jpg', type: 'jpeg' });
        releaseSample.push({ route, width, status: response.status() });
      }
    }
    mkdirSync('output/browser', { recursive: true });
    for (const language of ['uk', 'en']) {
      const prefix = language === 'en' ? '/en' : '';
      await page.goto(origin + prefix + '/portfolio/');
      for (const width of [390, 1440]) {
        await page.setViewportSize({ width, height: 844 });
        const extension = width === 390 ? '.avif' : '.webp';
        await page.waitForFunction(({ extension, language }) => {
          const image = document.querySelector('.portfolio-card-cover');
          if (!image.complete || !image.naturalWidth) return false;
          if (extension === '.webp') return new URL(image.currentSrc).pathname.endsWith(extension);
          if (language === 'en') return image.currentSrc.startsWith('data:image/avif;base64,');
          return image.currentSrc === document.querySelector('link[data-portfolio-compact-preload]').href;
        }, { extension, language });
        const image = page.locator('.portfolio-card-cover').first();
        await image.evaluate(image => image.decode());
        const selected = await image.evaluate(image => image.currentSrc);
        assert.ok(selected.startsWith('data:image/avif;base64,') || selected.includes(extension + '?'));
      }
      await page.setViewportSize({ width: 390, height: 844 });
      const scripts = [];
      page.on('request', request => scripts.push(request.url()));
      const reject = page.getByRole('button', { name: language === 'en' ? 'Reject analytics' : 'Відхилити аналітику', exact: true });
      if (await reject.isVisible()) await reject.click();
      assert.ok(!(await page.locator('script[src*="googletagmanager"]').count()));
      assert.ok(!scripts.some(url => url.includes('/project-catalog.json')));
      await page.locator('.catalog-years a[href="#year-2025"]').click();
      const card = page.locator('a.portfolio-card[data-project-id="zamartynivska-apartment"]');
      // The link name is available even while CV skips its offscreen heading.
      const cardName = await card.getAttribute('aria-label');
      assert.ok(cardName);
      await page.getByRole('link', { name: cardName, exact: true }).click();
      const trigger = page.locator('[data-gallery]').first();
      await trigger.click();
      assert.ok(await page.locator('dialog[open]').count());
      await page.keyboard.press('ArrowRight');
      await page.setViewportSize({width: 320, height: 640});
      assert.ok(await page.locator('.project-lightbox').evaluate(dialog => {
        const caption = dialog.querySelector('.lightbox-caption');
        const previous = caption.textContent;
        try {
          caption.textContent = previous.repeat(3);
          const bounds = caption.getBoundingClientRect();
          return bounds.top >= dialog.querySelector('img').getBoundingClientRect().bottom - 1
            && bounds.bottom <= dialog.getBoundingClientRect().bottom
            && dialog.scrollWidth <= dialog.clientWidth && dialog.scrollHeight <= dialog.clientHeight;
        } finally {
          caption.textContent = previous;
        }
      }), 'Long captions must fit below the photo at 320px');
      await page.setViewportSize({width: 390, height: 844});
      await page.keyboard.press('Escape');
      assert.equal(await page.locator('dialog[open]').count(), 0);
      assert.ok(await trigger.evaluate(element => element === document.activeElement));
      assert.equal(await page.locator('.header .nav a:visible').count(), 4);
      await page.locator('.header .nav a[href="#contact"]').click();
      assert.equal(await page.locator('.site-toggle,#mobile-menu').count(), 0);
      assert.ok(page.url().endsWith('#contact'));
      assert.equal(await page.locator('#contact a[href^="tel:"]').count(), 1);
      await page.waitForFunction(() => { const box = document.querySelector('#contact').getBoundingClientRect(); return box.top >= 0 && box.bottom <= innerHeight; });
      await page.screenshot({ path: 'output/browser/contact-' + language + '.jpg', type: 'jpeg' });
      await page.locator('.language a').filter({ hasText: language === 'en' ? 'UA' : 'EN' }).click();
      assert.equal(await page.locator('html').getAttribute('lang'), language === 'en' ? 'uk' : 'en');
    }
    const deferredMediaChecks = [];
    const followupRoutes = JSON.parse(readFileSync('scripts/mobile-si-followup-routes.json'))
      .routes.map(entry => entry.route);
    const top10Routes = JSON.parse(readFileSync('scripts/mobile-si-top10-routes.json'))
      .routes.map(entry => entry.route).filter(route => route !== '/' && route !== '/en/');
    const highSiManifest = JSON.parse(readFileSync('scripts/mobile-si-high-routes.json'));
    const highSiRoutes = highSiManifest.routes.map(entry => entry.route);
    const currentSiManifest = JSON.parse(readFileSync('scripts/mobile-si-2s-routes.json'));
    const zeroMarginSet = new Set([
      ...JSON.parse(readFileSync('scripts/mobile-si-target-routes.json')).routes,
      ...highSiRoutes,
      ...currentSiManifest.routes.map(entry => entry.route),
    ]);
    for (const route of [...new Set([
      '/portfolio/', '/en/portfolio/', '/en/portfolio/2020/sholts-restaurant-drohobych/',
      '/en/portfolio/2021/vasha-terasa-showroom/', ...followupRoutes, ...top10Routes, ...highSiRoutes
    ])]) {
      const probeContext = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
      try {
        const probe = await probeContext.newPage();
        const imageRequests = [];
        const pictureModules = [];
        probe.on('request', request => {
          const path = new URL(request.url()).pathname;
          if (request.resourceType() === 'image') imageRequests.push(path);
          if (path.startsWith('/assets/catalog-pictures/')) pictureModules.push(path);
        });
        await probe.goto(origin + route);
        const cover = probe.locator('.project-cover img,.portfolio-card-cover').first();
        assert.ok(await cover.count() > 0, route + ': expected an eager first-screen image');
        assert.equal(await cover.getAttribute('data-piskor-src'), null,
          route + ': first-screen cover must remain eager');
        await cover.evaluate(image => image.decode());
        assert.ok(await cover.evaluate(image => image.naturalWidth > 0), route + ': cover failed to decode');
        const pending = probe.locator('picture[data-piskor-deferred-media]').last();
        assert.equal(await pending.count() > 0, true, route + ': expected deferred media');
        assert.equal(await probe.locator('script[data-piskor-deferred-media-controller]')
          .getAttribute('data-piskor-deferred-media-root-margin'),
        zeroMarginSet.has(route) ? '0px 0px' : '250px 0px', route + ': route-scoped activation boundary');
        const imageIndex = await pending.locator('img').evaluate(image =>
          Array.prototype.indexOf.call(document.images, image));
        const initial = await pending.evaluate(picture => {
          const image = picture.querySelector('img');
          const top = picture.getBoundingClientRect().top;
          const fallback = picture.nextElementSibling;
          if (!image.hasAttribute('data-piskor-src') &&
              fallback?.hasAttribute('data-piskor-deferred-media-fallback')) {
            const template = document.createElement('template');
            template.innerHTML = fallback.textContent;
            return { top, source: template.content.querySelector('img').getAttribute('src'),
              srcsets: [...template.content.querySelectorAll('[srcset]')].map(node => node.getAttribute('srcset')) };
          }
          return { top, source: image.getAttribute('data-piskor-src'),
            srcsets: [...picture.querySelectorAll('[data-piskor-srcset]')]
              .map(node => node.getAttribute('data-piskor-srcset')) };
        });
        assert.ok(initial.top > 844 + 500, route + ': last image should stay outside the activation margin');
        const deferredPaths = [initial.source, ...initial.srcsets.flatMap(value =>
          value.split(',').map(item => item.trim().split(/\s+/)[0]))]
          .filter(Boolean).map(value => new URL(value, origin).pathname);
        assert.ok(!imageRequests.some(request => deferredPaths.includes(request)),
          route + ': far-offscreen media was requested before scrolling');
        const packedModule = await pending.evaluate(picture =>
          picture.closest('[data-portfolio-pictures]')?.getAttribute('data-portfolio-pictures') ?? null);
        if (['/portfolio/', '/en/portfolio/'].includes(route)) {
          assert.ok(packedModule, route + ': missing versioned picture module');
          assert.deepEqual(pictureModules, [], route + ': catalog modules must wait for the viewport');
        }
        await pending.scrollIntoViewIfNeeded();
        await probe.waitForFunction(index => {
          const image = document.images[index];
          return image && !image.closest('picture[data-piskor-deferred-media]') &&
            !image.hasAttribute('data-piskor-src') && image.complete && image.naturalWidth > 0;
        }, imageIndex);
        if (packedModule) {
          const requested = new URL(packedModule, origin).pathname;
          assert.equal(pictureModules.filter(path => path === requested).length, 1,
            route + ': the matching catalog module should load once');
        }
        deferredMediaChecks.push({ route, deferredBeforeScroll: true, decodedAfterScroll: true });
        if (route.includes('sholts-restaurant') || /\/portfolio\/\d{4}\/[^/]+\/$/.test(route)) {
          await probe.locator('button[data-gallery]').last().click();
          assert.equal(await probe.locator('dialog[open]').count(), 1, 'Deferred story gallery still opens');
          await probe.keyboard.press('Escape');
          assert.equal(await probe.locator('dialog[open]').count(), 0, 'Deferred story gallery still closes');
        }
      } finally {
        await probeContext.close();
      }
    }
    const noScriptContext = await browser.newContext({
      viewport: { width: 390, height: 844 }, javaScriptEnabled: false
    });
    try {
      const noScript = await noScriptContext.newPage();
      await noScript.goto(origin + '/en/portfolio/2020/sholts-restaurant-drohobych/');
      assert.ok(await noScript.locator('picture[data-piskor-deferred-media]').first().isHidden(),
        'The JavaScript placeholder must be hidden in no-JavaScript mode');
      const fallback = noScript.locator('noscript[data-piskor-deferred-media-fallback] picture').first();
      assert.ok(await fallback.isVisible(), 'Responsive native fallback must be visible without JavaScript');
      const fallbackImage = fallback.locator('img');
      await fallback.scrollIntoViewIfNeeded();
      await fallbackImage.evaluate(image => image.decode());
      assert.ok(await fallbackImage.evaluate(image => image.naturalWidth > 0));
      deferredMediaChecks.push({ route: '/en/portfolio/2020/sholts-restaurant-drohobych/',
        noJavaScriptResponsiveFallback: true });
    } finally {
      await noScriptContext.close();
    }
    const notFoundConsent = [];
    for (const [route, language, status] of [
      ['/404.html?lang=en', 'en', 200], ['/404.html?lang=uk', 'uk', 200],
      ['/404.html?lang=en&lang=uk', 'en', 200], ['/404.html?lang=uk&lang=en', 'uk', 200],
      ['/en/consent-regression-missing/', 'en', 404],
      ['/consent-regression-missing/?lang=en', 'en', 404],
      ['/consent-regression-missing/', 'uk', 404],
      ['/en/consent-regression-missing/?lang=uk', 'uk', 404],
      ['/en/consent-regression-missing/?lang=en&lang=uk', 'en', 404],
      ['/en/consent-regression-missing/?lang=uk&lang=en', 'uk', 404],
      ['/en/consent-regression-missing/?lang=unknown', 'en', 404]
    ]) {
      const context = await browser.newContext({ viewport: { width: 390, height: 900 } });
      try {
        // Model Pages' custom missing-document fallback only for these exact
        // nonexistent paths; all scripts/styles remain real generated assets.
        if (status === 404) await context.route(url =>
          ['/consent-regression-missing/', '/en/consent-regression-missing/'].includes(url.pathname), request =>
          request.request().resourceType() === 'document'
            ? request.fulfill({ status: 404, contentType: 'text/html', path: '_site/404.html' })
            : request.continue());
        const probe = await context.newPage();
        const analyticsRequests = [];
        await context.route(/https:\/\/(?:[^/]+\.)?(?:googletagmanager\.com|google-analytics\.com|analytics\.google\.com)\//, route => {
          analyticsRequests.push(route.request().url());
          return route.abort();
        });
        const response = await probe.goto(origin + route);
        assert.equal(response.status(), status, route);
        const english = language === 'en';
        assert.equal(await probe.locator('html').getAttribute('lang'), language, route);
        assert.equal(await probe.locator('#error-title span').first().textContent(), english ? 'This page' : 'Цієї сторінки', route);
        assert.deepEqual(await probe.locator('.header .nav a').allTextContents(), english
          ? ['Approach', 'Expertise', 'Portfolio', 'Contact']
          : ['Підхід', 'Напрями', 'Портфоліо', 'Контакти'], route);
        assert.equal(await probe.locator('.header .nav a').nth(2).getAttribute('href'),
          english ? '/en/portfolio/' : '/portfolio/', route);
        const banner = probe.locator('.analytics-consent');
        assert.ok(await banner.isVisible(), route + ': first-visit consent missing');
        assert.equal(await banner.locator('h2').textContent(), english ? 'Your privacy choices' : 'Ваш вибір щодо аналітики', route);
        assert.equal(await banner.getAttribute('aria-label'), english ? 'Analytics privacy preferences' : 'Налаштування приватності аналітики', route);
        assert.equal(await banner.locator('[data-choice="accepted"]').textContent(), english ? 'Allow analytics' : 'Дозволити аналітику', route);
        assert.equal(await banner.locator('[data-choice="rejected"]').textContent(), english ? 'Reject analytics' : 'Відхилити аналітику', route);
        assert.equal(await banner.locator('a').textContent(), english ? 'Google Privacy Policy ↗' : 'Політика конфіденційності Google ↗', route);
        const assertNoAnalytics = async () => {
          assert.deepEqual(analyticsRequests, [], route + ': analytics requested without consent');
          assert.equal(await probe.locator('script[src*="googletagmanager"]').count(), 0, route);
          assert.equal(await probe.evaluate(() => typeof window.gtag), 'undefined', route);
          assert.ok(!(await context.cookies()).some(cookie => cookie.name === '_ga' || cookie.name.startsWith('_ga_')), route);
        };
        await assertNoAnalytics();
        await banner.locator('[data-choice="rejected"]').click();
        assert.equal(await probe.evaluate(() => localStorage.getItem('piskor-analytics-choice-v1')), 'rejected', route);
        await assertNoAnalytics();
        const reloadResponse = await probe.reload();
        assert.equal(reloadResponse.status(), status, route);
        assert.equal(await probe.locator('html').getAttribute('lang'), language, route);
        assert.equal(await banner.isVisible(), false, route);
        assert.equal(await probe.locator('.analytics-preferences').getAttribute('aria-label'), english ? 'Analytics preferences' : 'Налаштування аналітики', route);
        await assertNoAnalytics();
        notFoundConsent.push({ route, status, language, firstParameterWins: true, analyticsRequests: 0, rejectionPersisted: true });
      } finally {
        await context.close();
      }
    }
    const consentContext = await browser.newContext();
    await consentContext.addInitScript(() => {
      window.addEventListener('click', event => {
        // Exercise the real link handlers without opening a contact app.
        if (event.target.closest?.('#contact a')) event.preventDefault();
      });
    });
    const consentPage = await consentContext.newPage();
    const contactLinks = {
      phone: 'tel:', email: 'mailto:', whatsapp: 'https://wa.me/', viber: 'viber:'
    };
    const catalogMethods = ['phone', 'whatsapp', 'viber'];
    const contactEvents = () => consentPage.evaluate(() => (window.dataLayer || [])
      .filter(entry => entry[0] === 'event' && entry[1] === 'contact_click')
      .map(entry => entry[2]));
    const checkContactEvents = async (methods, accepted, press = false) => {
      for (const method of methods) {
        const link = consentPage.locator(`#contact a[href^="${contactLinks[method]}"]`);
        if (press) await link.press('Enter');
        else await link.click();
      }
      const expectedMethods = accepted ? methods : [];
      assert.deepEqual(await contactEvents(), expectedMethods.map(contact_method => ({ contact_method })));
    };
    let tagRequests = 0;
    await consentPage.route('https://www.googletagmanager.com/gtag/js?**', route => {
      tagRequests++;
      return route.fulfill({ contentType: 'application/javascript', body: '/* analytics transport stub */' });
    });
    await consentPage.goto(origin + '/portfolio/');
    assert.equal(await consentPage.locator('script[src*="googletagmanager"]').count(), 0);
    await checkContactEvents(catalogMethods, false, true);
    await consentPage.getByRole('button', { name: 'Відхилити аналітику', exact: true }).click();
    await consentPage.reload();
    assert.equal(tagRequests, 0);
    await checkContactEvents(catalogMethods, false);
    await consentPage.getByRole('button', { name: 'Налаштування аналітики', exact: true }).click();
    await Promise.all([
      consentPage.waitForRequest(request => request.url().startsWith('https://www.googletagmanager.com/gtag/js')),
      consentPage.getByRole('button', { name: 'Дозволити аналітику', exact: true }).click()
    ]);
    assert.equal(await consentPage.locator('script[src*="googletagmanager"]').count(), 1);
    await consentPage.getByRole('button', { name: 'Налаштування аналітики', exact: true }).click();
    await consentPage.getByRole('button', { name: 'Дозволити аналітику', exact: true }).click();
    assert.equal(tagRequests, 1);
    await checkContactEvents(catalogMethods, true);
    await consentPage.reload();
    await consentPage.waitForFunction(() => document.querySelector('script[src*="googletagmanager"]'));
    await checkContactEvents(catalogMethods, true);
    await consentPage.goto(origin + '/interior-design/');
    await checkContactEvents(Object.keys(contactLinks), true);
    await consentPage.goto(origin + '/portfolio/');
    await consentPage.getByRole('button', { name: 'Налаштування аналітики', exact: true }).click();
    await Promise.all([
      consentPage.waitForEvent('load'),
      consentPage.getByRole('button', { name: 'Відхилити аналітику', exact: true }).click()
    ]);
    assert.equal(await consentPage.locator('script[src*="googletagmanager"]').count(), 0);
    await checkContactEvents(catalogMethods, false);
    await consentContext.close();
    assert.deepEqual(errors, []);
    mkdirSync('output/browser', { recursive: true });
    writeFileSync('output/browser/matrix.json', JSON.stringify({ matrix, homeRendering, interiorLandings, catalogRendering, compatibilityPages, nativeFonts, shencFonts, preloadChecks, mobileLcpChecks, releaseSample, deferredMediaChecks, notFoundConsent, errors }, null, 2));
    console.log('Browser validation: ' + matrix.length + ' project/viewport checks; bilingual gallery, focus, language, consent and contacts passed.');
    await browser.close();
    browser = null;
    await new Promise((resolve, reject) => {
      const density = spawn(process.execPath, ['scripts/check-case-density.cjs', origin,
        '--output', 'output/browser/case-density.json'], { stdio: 'inherit' });
      density.on('error', reject);
      density.on('exit', code => code === 0 ? resolve() : reject(Error('Image density validation exited ' + code)));
    });
  } catch (error) {
    if (page && !page.isClosed()) {
      await page.screenshot({ path: 'output/browser/failure.jpg', type: 'jpeg' });
      const diagnostics = await page.evaluate(() => ({
        url: location.href, viewport: innerWidth, client: document.documentElement.clientWidth,
        scroll: document.documentElement.scrollWidth,
        elements: [...document.querySelectorAll('body *')].map(element => {
          const box = element.getBoundingClientRect();
          return { tag: element.tagName, id: element.id, className: element.className,
            left: box.left, right: box.right, width: box.width, text: element.textContent.slice(0, 80) };
        }).filter(box => box.width > 0 && (box.right > innerWidth + .5 || box.left < -.5)).slice(0, 25)
      }));
      writeFileSync('output/browser/failure.json', JSON.stringify(diagnostics, null, 2));
      console.error(JSON.stringify(diagnostics, null, 2));
    }
    throw error;
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
