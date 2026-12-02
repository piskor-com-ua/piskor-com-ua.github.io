"""Apply the approved interior consent layout to the canonical controller."""

INTERIOR_LANDING_PAGES = frozenset({
    'interior-design/index.html',
    'en/interior-design/index.html',
})

COMMERCIAL_INTERIOR_PAGES = frozenset({
    'commercial-interiors/index.html',
    'en/commercial-interiors/index.html',
})
HERO_CONSENT_SELECTORS = dict.fromkeys(INTERIOR_LANDING_PAGES, '.interior-hero-copy')
HERO_CONSENT_SELECTORS.update(dict.fromkeys(COMMERCIAL_INTERIOR_PAGES, '.commercial-page .house-hero-copy'))

HERO_CONSENT_SLOT = '<!-- interior-hero-consent -->'

EXPLANATION = """      <p>${copy.description}</p>
      <a href="https://policies.google.com/privacy" target="_blank" rel="noopener noreferrer">${copy.learn} ↗</a>"""
FULL_COPY = '      <h2>${copy.title}</h2>\n' + EXPLANATION
LAYOUT = (
    '  const explanation = `\n' + EXPLANATION + '`;\n'
    """  const fullCopy = `<h2>${copy.title}</h2>${explanation}`;
  const landingCopy = `
      <div class="analytics-consent__full">${fullCopy}</div>
      <details class="analytics-consent__details">
        <summary>${copy.title}</summary>
        ${explanation}
      </details>
      <p class="analytics-consent__notice">${copy.notice}</p>`;
  controls.innerHTML = `"""
)


def interior_consent(controller, intro_selector='.interior-hero-copy'):
    replacements = (
        ("    accept: 'Allow analytics',",
         "    notice: 'Google Analytics is off until you choose.',\n    accept: 'Allow analytics',"),
        ("    accept: 'Дозволити аналітику',",
         "    notice: 'Аналітика Google вимкнена до вибору.',\n    accept: 'Дозволити аналітику',"),
        ("  const controls = document.createElement('section');",
         f"  const landingIntro = document.querySelector('{intro_selector}');\n"
         "  const controls = document.createElement('section');"),
        ('  controls.innerHTML = `', LAYOUT),
        (FULL_COPY, '      ${landingIntro ? landingCopy : fullCopy}'),
        ('  document.body.append(controls, reopen);',
         '  (landingIntro || document.body).append(controls);\n'
         "  document.addEventListener('DOMContentLoaded', () => document.body.append(reopen), { once: true });"),
    )
    for original, scoped in replacements:
        if controller.count(original) != 1:
            raise ValueError('Interior consent layout does not match the shared controller')
        controller = controller.replace(original, scoped, 1)
    return controller
