const form = document.getElementById("absence");
if (form) {
  const hours = document.getElementById("hours"), days = document.getElementById("days");
  const show = () => {
    const part = form.elements.whole.value === "part";
    hours.hidden = !part;
    days.hidden = part;
#if fixed
    hours.querySelectorAll("input").forEach(x => { x.required = part; });
#else
    if (part) hours.querySelectorAll("input").forEach(x => { x.required = true; });
#end
  };
  form.querySelectorAll("[name=whole]").forEach(x => x.addEventListener("change", show));
  show();
}
const text = document.getElementById("text");
if (text && text.maxLength > 0) {
  const left = document.createElement("p");
  left.className = "soft count";
  const count = () => { left.textContent = `${text.maxLength - text.value.length} characters left`; };
  text.after(left);
  text.addEventListener("input", count);
  count();
}
