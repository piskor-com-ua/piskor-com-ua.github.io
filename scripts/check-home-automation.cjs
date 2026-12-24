'use strict';
const assert = require('node:assert/strict');
const { measure } = require('./check-style-guide.cjs');
const checks = require('../docs/style-registry.json').components.demo.checks
  .map((check, index) => ({ ...check, id: 'demo/' + index }));

// Never request access to a real microphone. Exercise recognition, refusal and
// command buttons independently. Playback uses the browser's Web Audio engine.
module.exports = async function checkAutomation(browser, origin) {
  for (const lang of ['uk','en']) for (const width of [320,390,1440]) {
    const mobile = width < 701;
    const page = await browser.newPage({
      viewport: { width, height: width === 320 ? 568 : 900 },
      hasTouch: mobile, reducedMotion: width === 390 ? 'reduce' : 'no-preference'
    });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.setDefaultTimeout(6500);
    try {
      await page.addInitScript(() => {
        localStorage.setItem('piskor-analytics-choice-v1','rejected');
        window.SpeechRecognition = class {
          start() { window.testSpeech = this; }
          abort() { this.onend(); }
        };
      });
      const path = lang === 'uk' ? '/' : '/en/';
      await page.goto(origin + path + '#smart-home');
      const el = selector => page.locator(selector);
      const click = selector => el(selector).click();
      // The home controls are mounted only when the interactive chapter opens.
      async function checkPanel() {
        const panel = el('.automation-panel');
        await panel.evaluate(async node => {
          await Promise.allSettled(node.getAnimations({subtree:true})
            .filter(a => a.effect.getTiming().iterations !== Infinity).map(a => a.finished));
        });
        const { issues } = await page.evaluate(measure, { checks, mobile });
        assert.deepEqual(issues, {});
        assert.equal(await panel.evaluate(node => node.scrollWidth > node.clientWidth + 1), false);
      }
      async function group(name) {
        await click('[data-system-group="' + name + '"]');
        await checkPanel();
      }
      const device = name => click('[data-system="' + name + '"]:visible');
      await page.waitForFunction(() => document.querySelector('.story-sticky').dataset.stage === '4');
      if (mobile) await el('.mobile-automation-trigger').tap();
      else {
        await click('.home-fold');
        assert.equal(await el('#system-console').isVisible(), false);
        await click('.home-fold');
      }
      assert.equal(await el('.home-fold').isVisible(), !mobile);
      assert.equal(await el('[data-system-group]').count(), 9);
      await el('[data-system-section]:visible').first().waitFor({state: 'visible', timeout: 5000});
      assert.equal(await el('[data-system-section]:visible').count(), 1);
      await checkPanel();
      if (!mobile) {
        const checkHover = async selector => {
          const toggle = el(selector);
          await toggle.hover();
          await checkPanel();
          assert.equal(await toggle.evaluate(node => node.matches(':hover')), true);
        };
        await checkHover('.room-power');
        await checkHover('[data-system="presence"]');
        await group('drives');
        await checkHover('[data-curtains]');
        await group('light');
      }
      assert.equal(await el('#light-control').inputValue(), '75');
      await el('#light-control').press('ArrowDown');
      await click('.room-power');
      assert.equal(await el('#light-control').inputValue(),'0');
      await click('.room-power');
      assert.equal(await el('#light-output').textContent(),'74%');
      await click('[data-preset="1"]');
      assert.equal(await el('.automation-panel').getAttribute('data-theme'), 'night');
      await group('climate');
      const dial = el('.room-dial');
      const box = await dial.boundingBox();
      const point = {position:{ x: box.width / 2, y: box.height * .1 }};
      if (mobile) await dial.tap(point);
      else await dial.click(point);
      assert.equal(await el('#climate-control').inputValue(),'22');
      await click('[data-step="1"]');
      await el('#climate-control').press('ArrowRight');
      assert.equal(await el('#climate-output').textContent(),'24 °C');
      await group('media');
      assert.equal(await el('[data-play]').getAttribute('aria-pressed'), 'false');
      await click('[data-play]');
      await page.waitForSelector('[data-play][aria-pressed=true]');
      const first = await el('.room-track').textContent();
      await click('[data-track="1"]');
      await page.waitForSelector('[data-play][aria-pressed=true]');
      assert.notEqual(await el('.room-track').textContent(), first);
      await el('#system-volume').press('Home');
      assert.equal(await el('[data-system-output=volume]').textContent(),'0%');
      await click('[data-play]');
      await group('security');
      await device('armed');
      await device('motion');
      assert.match(await el('.sensor-status').textContent(), /рух|Motion/);
      await device('camera');
      await click('[data-camera=kitchen]');
      assert.ok((await el('.camera-still').getAttribute('style')).includes('kitchen'));
      await group('drives');
      await click('[data-curtains]');
      await device('gate');
      await group('security');
      assert.equal(await el('[data-system=gate]:visible').getAttribute('aria-pressed'),'true');
      await group('solar');
      await el('#system-solar').press('End');
      const load = el('.solar-readout div:nth-child(2) span');
      const before = await load.textContent();
      await group('home');
      await device('washer');
      await group('solar');
      assert.notEqual(await load.textContent(),before);
      const after = await load.textContent();
      await group('monitor');
      const status = await el('.monitor-readout').textContent();
      assert.ok(status.includes(after) && status.includes('24 °C'));
      await group('voice');
      assert.equal(await page.evaluate(() => !!window.testSpeech),false);
      await click('[data-listen]');
      await page.evaluate(() => window.testSpeech.onresult({results:[[{transcript:
        document.documentElement.lang === 'uk' ? 'Вимкни світло.' : 'Lights off.'}]]}));
      assert.equal(await el('#light-control').inputValue(),'0');
      await click('[data-listen]');
      await page.evaluate(() => { window.testSpeech.onerror(); window.testSpeech.onend(); });
      assert.match(await el('.voice-response').textContent(), /недоступне|unavailable/);
      await click('[data-command="0"]');
      assert.equal(await el('#light-control').inputValue(),'40');
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth),width);
      await click('[data-reset]');
      assert.equal(await el('#light-control').inputValue(),'75');
      assert.equal(await el('[data-system=motion]').getAttribute('aria-pressed'),'false');
      if (mobile) await click('.sheet-close');
      assert.deepEqual(errors, []);
      console.log('Smart home passed', lang, width);
    } catch (err) {
      err.message = lang + ' ' + width + ' ' + err.message;
      throw err;
    } finally { await page.close(); }
  }
};
