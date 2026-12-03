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

const editor = document.querySelector('.writing-line');
const specimen = editor.textContent;
function selectSpecimen() {
  if (editor.textContent !== specimen) return;
  window.getSelection().selectAllChildren(editor);
}
editor.addEventListener('focus', selectSpecimen, { once: true });
editor.addEventListener('click', selectSpecimen, { once: true });
