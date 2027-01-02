"use strict";
window.spoken = () => {
  const box = $("downloads"), files = window.IRONEYE.downloads;
  box.replaceChildren();
  if (!files.length) {
    const p = document.createElement("p");
    p.textContent = t("noFiles");
    box.append(p);
  }
  for (const f of files) {
    const a = document.createElement("a"), sum = document.createElement("p"), bdi = document.createElement("bdi");
    a.className = "button";
    a.href = f.url;
    a.textContent = t(`get.${f.system}`, { mb: num(f.mb) });
    sum.className = "sum";
    bdi.dir = "ltr";
    bdi.textContent = f.sha256;
    sum.append(t("sum"), " ", bdi);
    box.append(a, sum);
  }
};
speak();
