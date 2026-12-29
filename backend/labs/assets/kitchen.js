(function () {
  var dish = document.querySelector("form[data-base]");
  if (dish) {
    var out = document.getElementById("sum");
    var show = function () {
      var unit = Number(dish.dataset.base);
      dish.querySelectorAll("input[data-price]:checked").forEach(function (c) { unit += Number(c.dataset.price); });
      var n = Math.min(20, Math.max(1, parseInt(dish.elements.qty.value, 10) || 1));
      out.textContent = dish.dataset.money.replace("0.00", (unit * n / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
    };
    dish.addEventListener("input", show);
    show();
  }
  var address = document.getElementById("address");
  if (address) {
    var toggle = function () {
      var home = document.querySelector("input[name=mode]:checked").value === "delivery";
      address.hidden = !home;
      address.querySelectorAll("[data-need]").forEach(function (f) { f.required = home; });
    };
    document.querySelectorAll("input[name=mode]").forEach(function (r) { r.addEventListener("change", toggle); });
    toggle();
  }
})();
