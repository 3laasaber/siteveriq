const insert = document.getElementById("insert");
if (insert) {
  insert.addEventListener("click", () => {
    const text = document.getElementById("text"), module = document.getElementById("template").value;
#if fixed
    const at = text.selectionStart ?? text.value.length, before = text.value.slice(0, at), after = text.value.slice(text.selectionEnd ?? at);
    text.value = before + (before && !/\s$/.test(before) ? "\n" : "") + module + (after && !/^\s/.test(after) ? "\n" : "") + after;
#else
    text.value = module;
#end
    text.focus();
  });
}
