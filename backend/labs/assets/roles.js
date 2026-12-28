document.addEventListener('click', function (event) {
  if (event.target.matches('[data-print]')) window.print();
});
