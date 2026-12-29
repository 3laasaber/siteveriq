const read = () => { try { return JSON.parse(localStorage.getItem("quill-list")) || []; } catch { return []; } };
const write = list => localStorage.setItem("quill-list", JSON.stringify(list));

const add = document.querySelector("[data-keep]");
if (add) {
  const mark = () => { if (read().some(t => t.id === add.dataset.keep)) { add.textContent = "On my list"; add.disabled = true; } };
  add.addEventListener("click", () => { write([...read(), { id: add.dataset.keep, title: add.dataset.title, author: add.dataset.author }]); mark(); });
  mark();
}

const box = document.getElementById("kept");
if (box) {
  const said = document.getElementById("kept-said");
  const draw = () => {
    const list = read().reverse();
    said.textContent = list.length ? `${list.length} title${list.length === 1 ? "" : "s"}, the newest first` : "Your list is empty. Open a title in the catalogue and select \"Add to my list\".";
    box.replaceChildren(...list.map((t, i) => {
      const row = document.createElement("li"), link = document.createElement("a"), off = document.createElement("button");
      link.href = "/titles/" + encodeURIComponent(t.id);
      link.textContent = `${t.title}, ${t.author}`;
      off.type = "button";
      off.className = "ghost";
      off.textContent = "Remove";
      off.setAttribute("aria-label", `Remove ${t.title}`);
#if fixed
      off.onclick = () => { write(read().filter(x => x.id !== t.id)); draw(); };
#else
      off.onclick = () => { const all = read(); all.splice(i, 1); write(all); draw(); };
#end
      row.append(link, off);
      return row;
    }));
  };
  draw();
}
