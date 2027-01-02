const follow = [...document.querySelectorAll("[data-if]")];
const refresh = () => {
  for (const box of follow) {
    const on = document.querySelector(`input[name="${box.dataset.if}"]:checked`);
    box.hidden = !on || on.value !== box.dataset.is || on.closest(".q").hidden;
  }
};
if (follow.length) {
  document.addEventListener("change", refresh);
  addEventListener("pageshow", refresh);
  refresh();
}
const more = document.getElementById("more");
if (more) {
  const box = document.getElementById("options");
  const check = () => { more.hidden = box.children.length >= Number(more.dataset.most); };
  more.addEventListener("click", () => {
    const row = `<div class="option"><input name="option" aria-label="Answer ${box.children.length + 1}" maxlength="80"></div>`;
#if fixed
    box.insertAdjacentHTML("beforeend", row);
#else
    box.innerHTML += row;
#end
    box.lastElementChild.firstElementChild.focus();
    check();
  });
  check();
}
