(function () {
  var menu = document.querySelector('.masthead__menu');
  var nav = document.getElementById('site-nav');
  menu.addEventListener('click', function () {
    var open = nav.classList.toggle('is-open');
    menu.setAttribute('aria-expanded', String(open));
  });

  document.querySelectorAll('.qty [data-step]').forEach(function (button) {
    button.addEventListener('click', function () {
      var input = document.getElementById('qty');
      var next = (parseInt(input.value, 10) || 1) + Number(button.dataset.step);
      input.value = Math.min(10, Math.max(1, next));
    });
  });

  document.querySelectorAll('.thumb').forEach(function (thumb) {
    thumb.addEventListener('click', function () {
#if fixed
      var stage = document.querySelector('.gallery__stage img');
#else
      var stage = document.querySelector('.gallery__main img');
#end
      stage.src = thumb.dataset.full;
      stage.alt = thumb.dataset.alt;
      document.querySelectorAll('.thumb').forEach(function (t) { t.classList.toggle('is-active', t === thumb); });
    });
  });
})();
