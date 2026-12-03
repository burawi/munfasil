const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

if ('IntersectionObserver' in window && !reducedMotion.matches) {
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add('entered');
      observer.unobserve(entry.target);
    }
  }, { threshold: 0.2 });
  document.querySelectorAll('[data-reveal]').forEach(element => observer.observe(element));
}

for (const study of document.querySelectorAll('[data-study]')) {
  let animations = [];
  study.addEventListener('change', event => {
    for (const animation of animations) animation.cancel();
    animations = [];
    if (reducedMotion.matches || !event.target.matches('input[type=radio]')) return;

    const stage = study.querySelector('[data-transform]');
    const letters = stage.querySelectorAll('dd span');
    if (letters.length) {
      animations = Array.from(letters, (letter, index) => letter.animate([
        { opacity: 0.5, transform: `translateX(${(1.5 - index) * 0.11}em)` },
        { opacity: 1, transform: 'none' }
      ], { duration: 320, easing: 'ease-out' }));
    } else {
      animations = [stage.animate([
        { opacity: 0.55 }, { opacity: 1 }
      ], { duration: 260, easing: 'ease-out' })];
    }
  });
}

for (const select of document.querySelectorAll('[data-font-select]')) {
  const scope = select.closest('[data-font-scope]');
  select.addEventListener('change', () => {
    scope.dataset.face = select.value;
  });
}

for (const editor of document.querySelectorAll('[data-editable]')) {
  const textarea = editor instanceof HTMLTextAreaElement;
  const specimen = textarea ? editor.value : editor.textContent;
  function selectSpecimen() {
    if (textarea) {
      if (editor.value === specimen) editor.select();
    } else if (editor.textContent === specimen) {
      window.getSelection().selectAllChildren(editor);
    }
  }
  editor.addEventListener('focus', selectSpecimen, { once: true });
  editor.addEventListener('click', selectSpecimen, { once: true });
}

for (const comparison of document.querySelectorAll('[data-comparison]')) {
  const input = comparison.querySelector('[data-comparison-input]');
  const specimens = comparison.querySelectorAll('[data-comparison-output]');
  input.addEventListener('input', () => {
    for (const specimen of specimens) specimen.textContent = input.value;
  });
}
