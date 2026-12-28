document.addEventListener('DOMContentLoaded', () => {
  const burger = document.querySelector('[data-menu]');
  burger.onclick = () => {
    const shown = document.querySelector('#mainnav').classList.toggle('shown');
    burger.setAttribute('aria-expanded', shown);
  };

  const print = document.querySelector('[data-print]');
  if (print) print.onclick = () => window.print();

  const tabs = [...document.querySelectorAll('[role=tab]')];
#if fixed
  const panels = { 't-plan': 'p-plan', 't-who': 'p-who', 't-say': 'p-say' };
#else
  const panels = { 't-plan': 'p-plan', 't-who': 'p-who' };
#end
  function open(tab) {
    const panel = document.getElementById(panels[tab.id]);
    panel.hidden = false;
    document.querySelectorAll('[role=tabpanel]').forEach(p => { p.hidden = p !== panel; });
    tabs.forEach(t => { t.setAttribute('aria-selected', t === tab); t.tabIndex = t === tab ? 0 : -1; });
  }
  tabs.forEach((tab, i) => {
    tab.tabIndex = i ? -1 : 0;
    tab.onclick = () => open(tab);
    tab.onkeydown = ev => {
      const back = document.dir === 'rtl' ? 'ArrowRight' : 'ArrowLeft';
      const on = document.dir === 'rtl' ? 'ArrowLeft' : 'ArrowRight';
      const step = ev.key === on ? 1 : ev.key === back ? -1 : 0;
      if (!step) return;
      const next = tabs[(i + step + tabs.length) % tabs.length];
      next.focus();
      open(next);
    };
  });
});
