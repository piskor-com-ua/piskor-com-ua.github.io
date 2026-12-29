// Original Roboto rendering contract; blocked media makes this no PSI evidence.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');

module.exports = async function checkNativeFonts(browser, origin) {
  const { routes, annualInlineRoutes } = JSON.parse(execFileSync(process.env.PYTHON || 'python3', ['-c', [
    'import json, sys',
    "sys.path.insert(0, 'scripts')",
    'from collect_pagespeed import inventory',
    'from portfolio_picture_delivery import ANNUAL_CATALOG_PROFILES',
    "pages = inventory('_site', 'https://piskor.com.ua', 'font-contract')['pages']",
    "print(json.dumps({'routes': [page['route'] for page in pages],",
    "                  'annualInlineRoutes': ['/' + page.removesuffix('index.html') for page in ANNUAL_CATALOG_PROFILES]}))",
  ].join('\n')], { encoding: 'utf8' }));
  const separateWeightRoute = '/en/portfolio/2022/zabava-restaurant-sambir/';
  const sharedInlinePreloadRoutes = new Set([
    '/portfolio/2020/shenc-park-yavoriv/',
    '/portfolio/', '/en/portfolio/2024/',
    '/', '/en/',
    '/engineering-automation/',
    '/en/engineering-automation/',
    '/engineering-automation/smart-home-cost/',
    '/en/engineering-automation/smart-home-cost/',
    '/engineering-automation/before-renovation/',
    '/en/engineering-automation/before-renovation/',
    '/portfolio/2020/bartativ-house-reconstruction/',
    '/portfolio/2020/bortnianskoho-apartment/',
    '/portfolio/2020/dolce-flower-lviv/',
    '/portfolio/2020/family-house-solonka/',
    '/portfolio/2020/green-accent-loft-apartment/',
    '/portfolio/2020/meduza-lounge-lviv/',
    '/portfolio/2020/sholts-restaurant-drohobych/',
    '/portfolio/2020/urban-loft-odesa/',
    '/portfolio/2020/zhyvyi-khlib-bakery-lviv/',
    '/en/portfolio/2020/bartativ-house-reconstruction/',
    '/en/portfolio/2020/bortnianskoho-apartment/',
    '/en/portfolio/2020/dolce-flower-lviv/',
    '/en/portfolio/2020/family-house-solonka/',
    '/en/portfolio/2020/green-accent-loft-apartment/',
    '/en/portfolio/2020/meduza-lounge-lviv/',
    '/en/portfolio/2020/shenc-park-yavoriv/',
    '/en/portfolio/2020/sholts-restaurant-drohobych/',
    '/en/portfolio/2020/urban-loft-odesa/',
    '/en/portfolio/2020/zhyvyi-khlib-bakery-lviv/',
    '/portfolio/2021/aurum-blue-apartment-lviv/',
    '/portfolio/2021/berloha-lounge-bar-lviv/',
    '/portfolio/2021/davydiv-house/',
    '/portfolio/2021/light-classic-apartment-briukhovychi/',
    '/portfolio/2021/marko-luxe-restaurant-lviv/',
    '/portfolio/2021/pine-house-soluky/',
    '/portfolio/2021/turquoise-home-briukhovychi/',
    '/portfolio/2021/two-level-loft-lviv/',
    '/portfolio/2021/vasha-terasa-showroom/',
    '/en/portfolio/2021/aurum-blue-apartment-lviv/',
    '/en/portfolio/2021/berloha-lounge-bar-lviv/',
    '/en/portfolio/2021/davydiv-house/',
    '/en/portfolio/2021/light-classic-apartment-briukhovychi/',
    '/en/portfolio/2021/marko-luxe-restaurant-lviv/',
    '/en/portfolio/2021/pine-house-soluky/',
    '/en/portfolio/2021/turquoise-home-briukhovychi/',
    '/en/portfolio/2021/two-level-loft-lviv/',
    '/en/portfolio/2021/vasha-terasa-showroom/',
    '/portfolio/2022/childcare-centre-lviv/',
    '/portfolio/2022/shingle-house-pidriasne/',
    '/portfolio/2022/zabava-restaurant-sambir/',
    '/en/portfolio/2022/childcare-centre-lviv/',
    '/en/portfolio/2022/shingle-house-pidriasne/',
    '/en/portfolio/2023/apartment-shevchenka-lviv/',
    '/en/portfolio/2023/avalon-flex-apartment/',
    '/en/portfolio/2023/avalon-holiday-apartment/',
    '/en/portfolio/2023/coffee-power-lviv/',
    '/en/portfolio/2023/private-house-briukhovychi/',
    '/en/portfolio/2023/troyanda-zhytomyr/',
    '/en/portfolio/2023/troyanda/',
    '/en/portfolio/2023/two-storey-house-briukhovychi/',
    '/en/portfolio/2023/zamartynivska-40-apartment/',
    '/en/portfolio/2024/fitme-fitness-club/',
    '/en/portfolio/2024/markosoli-store/',
    '/en/portfolio/2024/markosoli-vault-store/',
    '/en/portfolio/2024/stavova-apartment/',
    '/en/portfolio/2024/domazhyr-house/',
    '/en/portfolio/2024/rosa-store/',
    '/en/portfolio/2025/continental-apartment/',
    '/en/portfolio/2025/franka-apartment/',
    '/en/portfolio/2025/gogolya-apartment/',
    '/en/portfolio/2025/lviv-apartment/',
    '/en/portfolio/2025/neoclassic-apartment/',
    '/en/portfolio/2025/vesteros-house/',
    '/en/portfolio/2025/zamartynivska-apartment/',
    '/en/portfolio/2026/briukhovychi-house/',
    '/en/portfolio/2026/gloss-nail-bar-lviv/',
    '/en/portfolio/2026/roksoliany-apartment/',
    '/en/portfolio/2026/vienna-classic-apartment/',
    '/portfolio/2026/vienna-classic-apartment/',
    '/private-house-architecture/',
    '/en/private-house-architecture/',
    '/portfolio/2023/apartment-shevchenka-lviv/',
    '/portfolio/2023/avalon-flex-apartment/',
    '/portfolio/2023/avalon-holiday-apartment/',
    '/portfolio/2023/coffee-power-lviv/',
    '/portfolio/2023/private-house-briukhovychi/',
    '/portfolio/2023/troyanda-zhytomyr/',
    '/portfolio/2023/troyanda/',
    '/portfolio/2023/two-storey-house-briukhovychi/',
    '/portfolio/2023/zamartynivska-40-apartment/',
    '/portfolio/2024/markosoli-vault-store/',
    '/portfolio/2024/stavova-apartment/',
    '/portfolio/2024/domazhyr-house/',
    '/portfolio/2024/fitme-fitness-club/',
    '/portfolio/2024/markosoli-store/',
    '/portfolio/2024/rosa-store/',
    '/portfolio/2025/continental-apartment/',
    '/portfolio/2025/franka-apartment/',
    '/portfolio/2025/gogolya-apartment/',
    '/portfolio/2025/lviv-apartment/',
    '/portfolio/2025/neoclassic-apartment/',
    '/portfolio/2025/vesteros-house/',
    '/portfolio/2025/zamartynivska-apartment/',
    '/portfolio/2026/briukhovychi-house/',
    '/portfolio/2026/roksoliany-apartment/',
    '/portfolio/2026/gloss-nail-bar-lviv/',
  ]);
  const inlineRoutes = new Set([
    '/', '/en/',
    '/en/portfolio/',
    ...annualInlineRoutes,
    separateWeightRoute,
    ...sharedInlinePreloadRoutes,
    '/interior-design/',
    '/en/interior-design/',
    '/commercial-interiors/',
    '/en/commercial-interiors/',
  ]);
  const originalCoverage = JSON.parse(execFileSync(process.env.PYTHON || 'python3', ['-c',
    "import json;from fontTools.ttLib import TTFont;print(json.dumps(sorted(TTFont('_site/assets/fonts/roboto-light-subset.woff2').getBestCmap())))",
  ], {encoding: 'utf8'}));
  const expand = range => [...range.matchAll(/U\+([0-9A-F]+)(?:-([0-9A-F]+))?/gi)]
    .flatMap(([, first, last]) => {
      const start = parseInt(first, 16), end = parseInt(last || first, 16);
      return Array.from({length: end - start + 1}, (_, index) => start + index);
    }).sort((a, b) => a - b);
  const rows = [];
  for (const width of [390, 701]) {
    const context = await browser.newContext({ viewport: { width, height: 900 } });
    try {
      let currentRoute;
      await context.route('**/*', route => ['image', 'media'].includes(route.request().resourceType())
        || (route.request().resourceType() === 'font' && !inlineRoutes.has(currentRoute))
        || new URL(route.request().url()).origin !== origin ? route.abort() : route.continue());
      const page = await context.newPage();
      let fonts = [];
      page.on('request', request => { if (request.resourceType() === 'font') fonts.push(new URL(request.url()).pathname); });
      for (const route of routes) {
        currentRoute = route;
        fonts = [];
        const response = await page.goto(origin + route, { waitUntil: 'load' });
        assert.equal(response.status(), 200, route);
        await page.evaluate(() => document.fonts.ready);
        const result = await page.evaluate(() => ({
          family: getComputedStyle(document.body).fontFamily,
          faces: [...document.styleSheets].flatMap(sheet => [...sheet.cssRules])
            .filter(rule => rule.type === CSSRule.FONT_FACE_RULE)
            .map(rule => ({family: rule.style.fontFamily, weight: rule.style.fontWeight,
              display: rule.style.fontDisplay, range: rule.style.unicodeRange,
              inline: rule.style.src.match(/data:font\/woff2;base64,[A-Za-z0-9+/=]+/)?.[0] ?? null,
              src: rule.style.src})),
          preloads: [...document.querySelectorAll('link[rel="preload"][as="font"]')]
            .map(link => ({ href: link.getAttribute('href'), media: link.media, type: link.type,
              crossOrigin: link.crossOrigin })),
        }));
        assert.ok(result.family.includes('Roboto'), route + ': original font family changed');
        if (route === separateWeightRoute) {
          const arrows = await page.evaluate(() => {
            const links = '.analytics-consent__copy a, .contact-phone, .footer-project-links a, .header-call';
            const diagonal = [...document.querySelectorAll(links)].map(a => getComputedStyle(a).fontFamily);
            const gallery = [...document.querySelectorAll('.gallery-grid button')].map(button =>
              getComputedStyle(button, '::after').fontFamily);
            const down = document.querySelector('.text-link[href="#project-story"] span');
            return { diagonal, gallery, down: getComputedStyle(down).fontFamily };
          });
          const expected = width <= 700 ? 'Roboto, "DejaVu Sans", PiskorArrow, Arial, sans-serif' : result.family;
          assert.ok(arrows.diagonal.length && arrows.gallery.length, route + ': missing arrow samples');
          for (const family of [...arrows.diagonal, ...arrows.gallery]) assert.equal(family, expected, route);
          assert.equal(arrows.down, result.family, route + ': story arrow must inherit the original font order');
        }
        if (inlineRoutes.has(route)) {
          const faces = result.faces.filter(face => face.family.replace(/["']/g, '') === 'Roboto');
          assert.equal(faces.length, 4, route + ': original complementary faces missing');
          const critical = faces.filter(face => face.inline);
          assert.equal(critical.length, 2);
          assert.deepEqual(critical.map(face => face.weight).sort(), ['300', '400']);
          assert.ok(faces.every(face => face.display === 'swap'));
          if (sharedInlinePreloadRoutes.has(route) || route === separateWeightRoute) {
            const sources = [...new Set(critical.map(face => face.inline))];
            assert.equal(sources.length, route === separateWeightRoute ? 2 : 1, route + ': Roboto source count');
            assert.deepEqual(result.preloads.map(preload => preload.href), sources, route + ': Roboto preload mismatch');
            for (const preload of result.preloads) {
              assert.equal(preload.type, 'font/woff2');
              assert.equal(preload.crossOrigin, 'anonymous');
            }
          } else {
            assert.deepEqual(result.preloads, [], route + ': inline font must not retain an unused preload');
          }
          if (route === '/portfolio/') {
            assert.ok(!fonts.some(path => path.includes('catalog-uk-critical-')), 'No separate catalog font request');
          }
          for (const weight of ['300', '400']) {
            const fallback = faces.filter(face => face.weight === weight && !face.inline);
            assert.equal(fallback.length, 1);
            const inline = critical.find(face => face.weight === weight);
            const a = expand(inline.range), b = expand(fallback[0].range);
            assert.ok([...'UAEN'].every(letter => a.includes(letter.codePointAt(0))),
              route + ': language switch requires UA and EN in the initial Roboto ' + weight + ' face');
            assert.equal(a.filter(code => b.includes(code)).length, 0, 'Font ranges overlap');
            assert.deepEqual([...a, ...b].sort((x, y) => x - y), originalCoverage,
              route + ': original full character coverage changed');
          }
          if (/^\/(?:en\/)?portfolio\/2021\/(berloha-lounge-bar-lviv|two-level-loft-lviv)\/$/.test(route)) {
            const timerCodes = Array.from('0123456789:', character => character.codePointAt(0));
            const regular = expand(critical.find(face => face.weight === '400').range);
            assert.ok(timerCodes.every(code => regular.includes(code)),
              route + ': native video timer requires all original glyphs in the inline regular face');
          }
          // Actual complementary font requests are allowed for this profile.
          // This remains a font contract probe, never a performance measurement.
          const complementary = expand(faces.find(face => !face.inline && face.weight === '300').range);
          const glyph = complementary.find(code => code > 32);
          assert.ok(glyph, route + ': complementary characters missing');
          await page.evaluate(async text => {
            await Promise.all(['300', '400'].map(weight => document.fonts.load(weight + ' 20px Roboto', text)));
            if (!['300', '400'].every(weight => document.fonts.check(weight + ' 20px Roboto', text))) {
              throw Error('Original complementary Roboto could not load');
            }
          }, 'ҐґЄєІіЇїЙйКиїв м² !? ' + String.fromCodePoint(glyph));
          assert.ok(fonts.some(url => url.includes('roboto-light-subset.woff2')));
          assert.ok(fonts.some(url => url.includes('roboto-regular-subset.woff2')));
        } else {
          assert.ok(result.preloads.some(link => link.href.includes('roboto-light')), route + ': original light-font preload missing');
        }
        assert.ok(result.preloads.every(link => link.media === ''), route + ': original font preload restricted by viewport');
        rows.push({ route, width, family: result.family, fontRequests: [...fonts],
          kind: inlineRoutes.has(route) ? 'actual-inline-and-complementary-fonts-media-blocked' : 'font-network-blocked' });
      }
    } finally {
      await context.close();
    }
  }
  return rows;
};
