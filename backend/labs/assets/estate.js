const show = document.querySelector(".gallery");
if (show) {
  let n = 1;
  show.querySelectorAll("[data-turn]").forEach(b => b.addEventListener("click", () => {
    n = (n - 1 + Number(b.dataset.turn) + 3) % 3 + 1;
    const img = show.querySelector("img");
    img.src = `/photos/${show.dataset.id}/${n}.svg`;
    img.alt = `${show.dataset.alt} ${n}`;
    show.querySelector("[role=status]").textContent = `${n} / 3`;
  }));
}

const calc = document.getElementById("calc");
if (calc) {
  const by = id => document.getElementById(id);
  const work = () => {
    const price = Number(by("c-price").value), down = Number(by("c-down").value), years = Number(by("c-years").value);
    const ok = price >= 50000 && price <= 9000000 && down >= 10 && down <= 90;
    by("c-err").textContent = ok ? "" : by("c-err").dataset.text;
    const amount = price * (100 - down) / 100;
    by("c-out").textContent = ok ? `${Math.ceil(Math.round(amount * (100 + 4 * years) / years / 12) / 100).toLocaleString("en-US")} ${calc.dataset.unit}` : "";
  };
  by("c-price").addEventListener("input", work);
  by("c-down").addEventListener("input", work);
#if fixed
  by("c-years").addEventListener("change", work);
#end
  calc.addEventListener("submit", ev => ev.preventDefault());
  work();
}
