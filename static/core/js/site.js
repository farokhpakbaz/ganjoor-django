(() => {
  const root = document.documentElement;
  const themeButton = document.querySelector('.theme-toggle');
  const menuButton = document.querySelector('.menu-toggle');
  const navigation = document.querySelector('.site-nav');

  themeButton?.addEventListener('click', () => {
    const nextTheme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    root.dataset.theme = nextTheme;
    localStorage.setItem('ganjoor-theme', nextTheme);
  });

  menuButton?.addEventListener('click', () => {
    const open = menuButton.getAttribute('aria-expanded') === 'true';
    menuButton.setAttribute('aria-expanded', String(!open));
    navigation?.classList.toggle('is-open', !open);
  });

  document.querySelector('[data-copy-poem]')?.addEventListener('click', async (event) => {
    const poem = document.querySelector('.poem-body');
    if (!poem) return;
    try {
      await navigator.clipboard.writeText(poem.textContent.trim());
      event.currentTarget.textContent = event.currentTarget.dataset.copiedLabel;
    } catch (_) {
      event.currentTarget.hidden = true;
    }
  });
})();
