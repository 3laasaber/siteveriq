const field = document.getElementById("kwh");
if (field && document.getElementById("calc")) {
  const pills = [...document.querySelectorAll("[data-kwh]")];
  const show = () => {
    const kwh = Number(field.value), ok = Number.isInteger(kwh) && kwh >= 100 && kwh <= 30000;
    document.getElementById("for").textContent = ok ? `For ${kwh.toLocaleString("en-US")} kWh a year, in whole euros:` : "Enter a whole number from 100 to 30,000.";
    for (const box of document.querySelectorAll("[data-price]")) {
      const cents = kwh * box.dataset.price + 365 * box.dataset.day;
      box.firstElementChild.textContent = ok ? "€" + Math.floor((cents + 50) / 100).toLocaleString("en-US") : "–";
    }
    for (const p of pills) p.setAttribute("aria-pressed", String(p.dataset.kwh === field.value));
  };
  for (const p of pills) p.addEventListener("click", () => {
#if fixed
    field.value = p.dataset.kwh;
    show();
#else
    show();
    field.value = p.dataset.kwh;
#end
  });
  field.addEventListener("input", show);
#if fixed
  show();
#end
}
