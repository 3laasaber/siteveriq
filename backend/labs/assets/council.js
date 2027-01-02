const list = document.getElementById("slides");
if (list && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
  const items = [...list.children];
  let at = 0, run = true;
  setInterval(() => {
    if (!run) return;
#if fixed
    if (list.matches(":hover") || list.contains(document.activeElement)) return;
#end
    items[at].hidden = true;
    at = (at + 1) % items.length;
    items[at].hidden = false;
  }, 4000);
#if fixed
  const pause = document.getElementById("pause"), stop = pause.textContent;
  pause.addEventListener("click", () => { run = !run; pause.textContent = run ? stop : pause.dataset.go; });
#end
} else if (list) {
  for (const x of list.children) x.hidden = false;
#if fixed
  document.getElementById("pause").remove();
#end
}
const pick = document.getElementById("pick");
if (pick) {
  const { dept, day } = pick.elements;
  const show = query => { location.search = new URLSearchParams(query); };
  dept.addEventListener("change", () => show({ dept: dept.value, day: day.value }));
#if fixed
  day.addEventListener("change", () => show({ dept: dept.value, day: day.value }));
#else
  day.addEventListener("change", () => show({ day: day.value }));
#end
}
