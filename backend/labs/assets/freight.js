const form = document.getElementById("addresses");
if (form) {
  const box = (side, name) => form.elements[`${side}_${name}`];
  const all = ["name", "street", "town", "postcode", "phone"];
  document.getElementById("swap").addEventListener("click", () => {
#if fixed
    for (const k of all) {
#else
    for (const k of ["name", "street", "town", "phone"]) {
#end
      const a = box("from", k), b = box("to", k);
      [a.value, b.value] = [b.value, a.value];
    }
    known.replaceChildren();
  });
  const known = document.getElementById("known"), name = box("to", "name");
  let turn = 0;
  name.addEventListener("input", async () => {
    const mine = ++turn, q = name.value.trim();
    const rows = q.length > 1 ? await fetch("/addresses/suggest?q=" + encodeURIComponent(q)).then(r => r.json()).catch(() => []) : [];
    if (mine !== turn) return;
    known.replaceChildren(...rows.map(a => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "pick";
      b.textContent = `${a.name}, ${a.street}, ${a.town}`;
      b.addEventListener("click", () => { for (const k of all) box("to", k).value = a[k]; known.replaceChildren(); name.focus(); });
      return b;
    }));
  });
}
