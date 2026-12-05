(function () {
  const modules = new Map();
  const requested = new WeakSet();
  const script = document.currentScript;
  const selector = 'picture[data-piskor-deferred-media]';
  let observer;

  async function reveal(picture) {
    if (requested.has(picture)) return;
    requested.add(picture);
    observer?.unobserve(picture);
    const link = picture.closest('[data-project-id]');
    const url = link.closest('[data-portfolio-pictures]').dataset.portfolioPictures;
    const fallback = picture.nextElementSibling;
    let markup;
    try {
      if (!modules.has(url)) {
        modules.set(url, import(url).catch(error => {
          modules.delete(url);
          throw error;
        }));
      }
      markup = (await modules.get(url)).default[link.dataset.projectId];
    } catch {
      // The native fallback remains usable if the module cannot be delivered.
    }
    const template = document.createElement('template');
    template.innerHTML = markup || fallback.textContent;
    picture.replaceWith(template.content);
  }

  const pictures = document.querySelectorAll(selector);
  if ('IntersectionObserver' in window) {
    observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (entry.isIntersecting) reveal(entry.target);
      }
    }, { rootMargin: script.dataset.piskorDeferredMediaRootMargin });
  }
  for (const picture of pictures) {
    const link = picture.closest('[data-project-id]');
    link.addEventListener('focusin', () => reveal(picture), { once: true });
    link.addEventListener('click', () => reveal(picture), { once: true });
    if (observer) observer.observe(picture);
    else reveal(picture);
  }
})();
