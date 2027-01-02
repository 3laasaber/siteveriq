const order = document.getElementById("order");
if (order) {
  const out = document.getElementById("sum"), { group, off, fee } = order.dataset, day = order.elements.day;
  const english = document.documentElement.lang === "en";
  const words = n => english ? `${n} dirhams` : n % 100 > 10 ? `${n} درهمًا` : n % 100 > 2 ? `${n} دراهم` : `${n} درهم`;
  let last = 0;
  const show = () => {
    const boxes = [...order.querySelectorAll("[data-price]")], n = Object.fromEntries(boxes.map(b => [b.name, Number(b.value)]));
    if (boxes.some(b => !b.validity.valid) || !(n.adult + n.student)) { out.textContent = "–"; return; }
    const free = Math.min(Number(day.selectedOptions[0].dataset.free), n.adult);
    let sum = boxes.reduce((s, b) => s + b.value * b.dataset.price, 0) - free * order.elements.adult.dataset.price;
#if fixed
    if (n.adult - free + n.student + n.child >= group) sum -= Math.floor(sum * off / 100);
#else
    if (n.adult + n.student + n.child + n.small >= group) sum -= Math.floor(sum * off / 100);
#end
    if (sum) sum += Number(fee);
#if fixed
    last = sum;
#else
    last = Math.max(last, sum);
#end
    out.textContent = words(last);
  };
  order.addEventListener("input", show);
  order.addEventListener("change", show);
  show();
}
