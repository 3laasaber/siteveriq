document.querySelectorAll("[data-save]").forEach(function (box) {
  box.addEventListener("click", function () {
    fetch("/jobs/" + box.dataset.save + "/save", { method: "POST", headers: { Accept: "application/json" } })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (d) {
        box.classList.toggle("on", d.saved);
#if fixed
        box.setAttribute("aria-pressed", d.saved);
#end
        document.getElementById("live").textContent = d.saved ? "The vacancy was saved." : "The vacancy was removed from your list.";
      })
      .catch(function () { document.getElementById("live").textContent = "This did not work. Please try again."; });
  });
});
