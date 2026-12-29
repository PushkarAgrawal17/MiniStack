/**
 * MiniStack client-side logic.
 *   1. CSRF handling for every AJAX POST            (jQuery)
 *   2. Debounced live search in the navbar          (jQuery)
 *   3. Real-time voting                             (jQuery)
 *   4. AJAX comments                                (jQuery)
 *   5. "Filter tags..." box in the sidebar          (vanilla JS)
 *   6. Dark / light theme toggle                    (vanilla JS)
 */
(function ($) {
  'use strict';

  /* ---------- CSRF ---------- */
  function getCookie(name) {
    var match = document.cookie.split('; ').find(function (c) { return c.indexOf(name + '=') === 0; });
    return match ? decodeURIComponent(match.split('=')[1]) : null;
  }
  function csrfToken() {
    return getCookie('csrftoken') || $('meta[name="csrf-token"]').attr('content');
  }
  $.ajaxSetup({
    beforeSend: function (xhr, settings) {
      var safe = /^(GET|HEAD|OPTIONS|TRACE)$/i.test(settings.type);
      if (!safe && !this.crossDomain) { xhr.setRequestHeader('X-CSRFToken', csrfToken()); }
    }
  });

  /* ---------- Helpers ---------- */
  function debounce(fn, wait) {
    var timer;
    return function () {
      var ctx = this, args = arguments;
      clearTimeout(timer);
      timer = setTimeout(function () { fn.apply(ctx, args); }, wait);
    };
  }

  // Alert built with .text() so server text can never inject HTML.
  function flash(message, level) {
    var $alert = $('<div class="alert alert-dismissible fade show" role="alert"></div>')
      .addClass('alert-' + (level || 'danger'))
      .text(message)
      .append('<button type="button" class="btn-close" data-bs-dismiss="alert"></button>');
    $('#flash-area').append($alert);
    setTimeout(function () { $alert.alert('close'); }, 4000);
  }

  /* ---------- Live search ---------- */
  var $input = $('#live-search-input');
  var $results = $('#live-search-results');
  var searchXhr = null;

  function renderResults(items) {
    $results.empty();
    if (!items.length) {
      $results.append($('<div class="search-empty"></div>').text('No matching questions'));
    }
    $.each(items, function (_, item) {
      var $row = $('<a class="search-item"></a>').attr('href', item.url);
      $row.append($('<div class="search-title"></div>').text(item.title));
      var $tags = $('<div class="d-flex flex-wrap gap-1 mt-1"></div>');
      $.each(item.tags, function (_, t) {
        $tags.append($('<span class="tag-pill"></span>').text(t));
      });
      $results.append($row.append($tags));
    });
    $results.removeClass('d-none');
  }

  var runSearch = debounce(function () {
    var q = $.trim($input.val());
    if (q.length < 2) { $results.addClass('d-none').empty(); return; }
    if (searchXhr) { searchXhr.abort(); }          // ignore stale responses
    searchXhr = $.getJSON($input.data('url'), { q: q })
      .done(function (data) { renderResults(data.results); })
      .fail(function (xhr, status) { if (status !== 'abort') { $results.addClass('d-none'); } });
  }, 300);

  $input.on('input', runSearch);
  $input.on('keydown', function (e) { if (e.key === 'Escape') { $results.addClass('d-none'); } });
  $(document).on('click', function (e) {
    if (!$(e.target).closest('#live-search-results, #live-search-input').length) {
      $results.addClass('d-none');
    }
  });

  /* ---------- Voting ---------- */
  $(document).on('click', '.vote-btn', function () {
    var $btn = $(this);
    var $pill = $btn.closest('.vote-pill');
    var $buttons = $pill.find('.vote-btn').prop('disabled', true);   // block double clicks

    $.post($btn.data('url'), { value: $btn.data('value') })
      .done(function (res) {
        $pill.find('.vote-score').text(res.score);
        $pill.find('.vote-btn').removeClass('active');
        if (res.my_vote === 1) { $pill.find('.up').addClass('active'); }
        if (res.my_vote === -1) { $pill.find('.down').addClass('active'); }
        // Update every place this author's reputation is shown on the page.
        $('.author-rep[data-user-id="' + res.author_id + '"]').text(res.author_reputation);
      })
      .fail(function (xhr) {
        var body = xhr.responseJSON || {};
        if (xhr.status === 401 && body.login_url) { window.location.href = body.login_url; return; }
        flash(body.error || 'Could not register your vote. Please try again.', 'danger');
      })
      .always(function () { $buttons.prop('disabled', false); });
  });

  /* ---------- Comments (AJAX; the form also works without JS) ---------- */
  $(document).on('submit', '.comment-form', function (e) {
    e.preventDefault();
    var $form = $(this);
    var $comments = $form.closest('.comments');
    var $btn = $form.find('button[type="submit"]').prop('disabled', true);
    var $error = $form.find('.comment-error').text('');

    $.post($form.attr('action'), $form.serialize())
      .done(function (res) {
        $comments.find('.no-comments').remove();
        $comments.find('.comment-list').append(res.html);   // HTML escaped by Django template
        $comments.find('.comment-count').text(res.count);
        $form.find('textarea').val('');
      })
      .fail(function (xhr) {
        var body = xhr.responseJSON || {};
        if (xhr.status === 401 && body.login_url) { window.location.href = body.login_url; return; }
        $error.text(body.error || 'Could not add comment.');
      })
      .always(function () { $btn.prop('disabled', false); });
  });
})(jQuery);

/* ---------- Tag filter (vanilla JS) ---------- */
(function () {
  'use strict';
  var input = document.getElementById('tag-filter');
  if (!input) { return; }
  var pills = document.querySelectorAll('#tag-cloud .tag-item');
  var empty = document.getElementById('tag-empty');

  input.addEventListener('input', function () {
    var term = input.value.trim().toLowerCase();
    var visible = 0;
    pills.forEach(function (pill) {
      var match = pill.getAttribute('data-name').toLowerCase().indexOf(term) !== -1;
      pill.classList.toggle('d-none', !match);
      if (match) { visible++; }
    });
    if (empty) { empty.classList.toggle('d-none', visible !== 0 || pills.length === 0); }
  });
})();

/* ---------- Theme toggle (vanilla JS) ---------- */
(function () {
  'use strict';
  var btn = document.getElementById('theme-toggle');
  if (!btn) { return; }
  var root = document.documentElement;

  function paint() {
    var dark = root.getAttribute('data-bs-theme') === 'dark';
    btn.innerHTML = dark ? '<i class="bi bi-sun"></i>' : '<i class="bi bi-moon-stars"></i>';
  }
  btn.addEventListener('click', function () {
    var next = root.getAttribute('data-bs-theme') === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-bs-theme', next);
    try { localStorage.setItem('theme', next); } catch (e) { /* storage blocked: ignore */ }
    paint();
  });
  paint();
})();
