(() => {
  const $ = (sel, fn) => document.querySelectorAll(sel).forEach(fn);
  $('[data-menu]', b => {
    const sheet = document.getElementById(b.getAttribute('aria-controls'));
    const set = on => { sheet.hidden = !on; b.setAttribute('aria-expanded', on); };
    b.addEventListener('click', ev => { ev.stopPropagation(); set(sheet.hidden); });
    document.addEventListener('click', ev => { if (!sheet.contains(ev.target)) set(false); });
    document.addEventListener('keydown', ev => { if (ev.key === 'Escape') set(false); });
  });
  $('[data-dismiss]', b => b.addEventListener('click', () => b.parentElement.remove()));
  $('[data-open]', b => b.addEventListener('click', () => document.getElementById(b.dataset.open).showModal()));
  $('[data-close]', b => b.addEventListener('click', () => b.closest('dialog').close()));
#if fixed
  $('[data-deactivate]', b => b.addEventListener('click', () => document.getElementById('deactivate').showModal()));
#else
  $('[data-suspend]', b => b.addEventListener('click', () => document.getElementById('deactivate').showModal()));
#end
})();
