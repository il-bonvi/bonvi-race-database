// Apre/chiude un blocco (anno, mese) animando l'altezza.
export function apriChiudi(el, apri, display, fine) {
  el._anim?.cancel();
  if (!el.animate || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    el.style.display = apri ? display : 'none';
    fine?.();
    return;
  }
  el.style.display = display;
  el.style.overflow = 'hidden';
  const cs = getComputedStyle(el);
  const pieno = { height: `${el.offsetHeight}px`, paddingTop: cs.paddingTop, paddingBottom: cs.paddingBottom };
  const zero = { height: '0px', paddingTop: '0px', paddingBottom: '0px' };
  // Durata in base all'altezza, entro limiti
  const duration = Math.min(450, 220 + el.offsetHeight / 12);
  const anim = el.animate(apri ? [zero, pieno] : [pieno, zero], { duration, easing: 'cubic-bezier(0.4, 0, 0.2, 1)', fill: 'forwards' });
  el._anim = anim;
  anim.onfinish = () => {
    el.style.overflow = '';
    if (!apri) el.style.display = 'none';
    anim.cancel();
    fine?.();
  };
}
