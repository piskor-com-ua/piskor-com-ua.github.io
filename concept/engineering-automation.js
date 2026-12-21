(() => {
  'use strict';
  const demo = document.querySelector('[data-engineering-demo]');
  if (!demo || demo.dataset.ready) return;
  const frames = new Map([...demo.querySelectorAll('[data-demo-frame]')].map(frame => [frame.dataset.demoFrame, frame]));
  const stage = demo.querySelector('.engineering-demo-stage');
  const loading = demo.querySelector('.engineering-demo-loading');
  const loadingLabel = loading.textContent;
  const temperature = demo.querySelector('#heating-target');
  const dial = demo.querySelector('.room-dial');
  const thermostat = demo.querySelector('[data-thermostat]');
  const temperatureValue = demo.querySelector('[data-temperature-value]');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let active = frames.get('living-day');
  let request = 0;

  const meter = demo.querySelector('#room-level');
  const percentage = demo.querySelector('[data-level]');
  const power = demo.querySelector('.room-power');
  const fold = demo.querySelector('.room-fold');
  const picker = demo.querySelector('.engineering-system-picker');
  const desktop = matchMedia('(min-width: 901px)');
  let lastLevel = 100;

  function setLight(value) {
    const level = Number(value);
    if (level) lastLevel = level;
    meter.value = level;
    meter.setAttribute('aria-valuetext', level + '%');
    percentage.value = level + '%';
    power.setAttribute('aria-checked', String(level > 0));
    demo.style.setProperty('--level', level + '%');
    // Leave some ambient daylight even with the room lights off.
    demo.style.setProperty('--daylight', .6 + level * .004);
    demo.style.setProperty('--lamplight', .21 + level * .0079);
  }
  meter.addEventListener('input', () => setLight(meter.value));
  power.addEventListener('click', () => setLight(meter.valueAsNumber ? 0 : lastLevel));

  function expand(open) {
    fold.setAttribute('aria-expanded', String(open));
    demo.querySelectorAll('.room-panel').forEach(panel => { panel.inert = !open; });
  }
  fold.addEventListener('click', () => expand(fold.getAttribute('aria-expanded') !== 'true'));
  desktop.addEventListener('change', () => expand(true));

  // Move the highlight on the glass without moving the pointer targets.
  demo.querySelectorAll('.room-panel').forEach(panel => {
    panel.addEventListener('pointermove', event => {
      if (!desktop.matches || reduced.matches || event.pointerType !== 'mouse' || event.buttons) return;
      const rect = panel.getBoundingClientRect();
      const x = 45 * (event.clientX - rect.left) / rect.width;
      const y = 25 * (event.clientY - rect.top) / rect.height;
      panel.style.setProperty('--reflection', x + '% ' + y + '%');
    });
  });

  function moveSelection() {
    const label = picker.querySelector('input:checked + label');
    picker.style.setProperty('--tab-left', label.offsetLeft + 'px');
    picker.style.setProperty('--tab-top', label.offsetTop + 'px');
    picker.style.setProperty('--tab-width', label.offsetWidth + 'px');
  }
  picker.addEventListener('change', () => { expand(true); moveSelection(); });
  new ResizeObserver(moveSelection).observe(picker);
  document.fonts.ready.then(moveSelection);
  moveSelection();

  // Keep the native range for keyboard and assistive input. Map the visible
  // arc from lower left to lower right, ignoring the gap below the dial.
  function adjust(value) {
    temperature.value = String(value);
    temperature.dispatchEvent(new Event('input'));
  }
  function turn(event) {
    const rect = temperature.getBoundingClientRect();
    const x = event.clientX - rect.left - rect.width / 2;
    const y = event.clientY - rect.top - rect.height / 2;
    if (Math.hypot(x, y) < rect.width * .18) return;
    const angle = Math.atan2(x, -y) * 180 / Math.PI;
    if (Math.abs(angle) <= 150) adjust(Math.round(21 + angle / 27));
  }
  dial.addEventListener('pointerdown', event => {
    if (!event.isPrimary || event.button !== 0) return;
    event.preventDefault();
    temperature.focus({ preventScroll: true });
    dial.setPointerCapture(event.pointerId);
    turn(event);
  });
  dial.addEventListener('pointermove', event => {
    if (dial.hasPointerCapture(event.pointerId)) turn(event);
  });
  demo.querySelectorAll('[data-step]').forEach(button => {
    button.addEventListener('click', () => adjust(temperature.valueAsNumber + Number(button.dataset.step)));
  });

  function selected() {
    const system = demo.querySelector('input[name="engineering-system"]:checked')?.value;
    const choice = demo.querySelector('input[name="state-' + system + '"]:checked');
    return { system, choice, frame: frames.get(choice?.dataset.frame || (system === 'heating' ? 'heating-detail' : 'living-day')) };
  }

  function setTemperature(value) {
    const target = Math.max(16, Math.min(26, Number(value)));
    temperature.value = String(target);
    temperatureValue.value = target + '°C';
    temperature.setAttribute('aria-valuetext', target + '°C');
    demo.style.setProperty('--arc', (target - 16) * 27 + 'deg');
    thermostat.value = target + '°';
    demo.classList.toggle('is-eco', target < 21);
  }

  async function show() {
    const { frame, choice } = selected();
    if (!frame) return;
    const currentRequest = ++request;
    if (choice?.dataset.temperature) setTemperature(choice.dataset.temperature);
    if (frame === active) { loading.hidden = true; stage.removeAttribute('aria-busy'); return; }
    const image = frame.querySelector('img');
    image.loading = 'eager';
    loading.textContent = loadingLabel;
    loading.hidden = false;
    stage.setAttribute('aria-busy', 'true');
    try {
      await image.decode();
      if (currentRequest !== request) return;
      frame.classList.add('is-preparing');
      // Commit the decoded, transparent frame before starting its crossfade.
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      if (currentRequest !== request) { frame.classList.remove('is-preparing'); return; }
      const previous = active;
      previous.classList.remove('is-active');
      previous.classList.add('is-retiring');
      previous.setAttribute('aria-hidden', 'true');
      frame.classList.remove('is-preparing', 'is-retiring');
      frame.classList.add('is-active');
      frame.removeAttribute('aria-hidden');
      active = frame;
      demo.dataset.currentFrame = frame.dataset.demoFrame;
      const retire = () => { if (previous !== active) previous.classList.remove('is-retiring'); };
      if (reduced.matches) retire(); else setTimeout(retire, 450);
    } catch {
      if (currentRequest !== request) return;
      // If a requested image cannot load, retain the previous complete scene.
      loading.textContent = demo.dataset.errorLabel;
    } finally {
      if (currentRequest === request) { stage.removeAttribute('aria-busy'); if (active === frame) loading.hidden = true; }
    }
  }

  demo.querySelectorAll('input[type="radio"]').forEach(input => input.addEventListener('change', show));
  temperature.addEventListener('input', () => {
    demo.querySelectorAll('input[name="state-heating"]').forEach(input => { input.checked = Number(input.dataset.temperature) === Number(temperature.value); });
    setTemperature(temperature.value);
  });
  demo.querySelectorAll('.engineering-state-picker label,.engineering-system-picker label').forEach(label => {
    label.addEventListener('pointerenter', () => {
      const input = document.getElementById(label.htmlFor);
      const target = input.dataset.frame || demo.querySelector('input[name="state-' + input.value + '"]:checked')?.dataset.frame;
      const image = frames.get(target)?.querySelector('img');
      if (image) image.loading = 'eager';
    });
  });
  const initial = selected().frame;
  if (!initial) return;
  frames.forEach(frame => { frame.classList.remove('is-active'); if (frame !== initial) frame.setAttribute('aria-hidden', 'true'); });
  initial.classList.add('is-active');
  active = initial;
  demo.dataset.currentFrame = initial.dataset.demoFrame;
  setTemperature(selected().choice?.dataset.temperature || 22);
  demo.querySelector('.engineering-temperature-adjust').hidden = false;
  demo.querySelector('.room-light').hidden = false;
  fold.hidden = false;
  setLight(meter.value);
  demo.classList.add('is-enhanced');
  demo.dataset.ready = 'true';
})();
