/* Garden of Ilm: progress, player, filters and search. No framework, no tracking.
   Progress lives in localStorage under one key and never leaves the browser. */
(function () {
  'use strict';
  var doc = document.documentElement;
  var ROOT = doc.dataset.root || '';
  var IX = doc.dataset.ix || '';          // "index.html" in file previews, empty on the real site
  var KEY = 'goi:v1';
  var $ = function (s, el) { return (el || document).querySelector(s); };
  var $$ = function (s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); };
  var watchUrl = function (id, ctx) { return ROOT + 'watch/' + id + '/' + IX + (ctx || ''); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  var fold = function (s) {
    return String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/[\u064B-\u065F\u0670]/g, '').replace(/[أإآ]/g, 'ا').replace(/ة/g, 'ه').replace(/ى/g, 'ي')
      .replace(/[’'ʿʾ‘`]/g, '').toLowerCase();
  };

  /* ------------------------------------------------------------ state */
  var S = { d: {}, p: {}, l: null, h: [] };
  try { var raw = localStorage.getItem(KEY); if (raw) S = Object.assign(S, JSON.parse(raw)); } catch (e) {}
  function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} }
  function isDone(id) { return !!S.d[id]; }
  function setDone(id, on) { if (on) { S.d[id] = Date.now(); } else { delete S.d[id]; } save(); paint(); }
  function touch(id, ctx) {
    S.l = { id: id, c: ctx || '', t: Date.now() };
    S.h = [id].concat((S.h || []).filter(function (x) { return x !== id; })).slice(0, 30);
    save();
  }

  /* ------------------------------------------------------------ theme */
  var tbtn = $('[data-theme-toggle]');
  if (tbtn) tbtn.addEventListener('click', function () {
    var next = doc.dataset.theme === 'dark' ? 'light' : 'dark';
    doc.dataset.theme = next;
    try { localStorage.setItem('goi:theme', next); } catch (e) {}
  });

  /* ------------------------------------------------------------ progress paint */
  function groups(v) {
    return String(v || '').split('|').map(function (g) { return g.split(' ').filter(Boolean); })
      .filter(function (g) { return g.length; });
  }
  // A book taught in several explanations lists each one as a group ("a b|c d").
  // best: the explanation furthest along, shown on the bar, so finishing any one finishes the book.
  // go: where to resume, the one holding the last lesson watched, else the furthest one not finished.
  function pick(gs, labels) {
    var all = gs.map(function (ids, i) {
      var n = ids.filter(isDone).length;
      return { ids: ids, n: n, f: n / ids.length, label: (labels && labels[i]) || '',
               hasLast: !!(S.l && ids.indexOf(S.l.id) > -1) };
    });
    if (!all.length) all = [{ ids: [], n: 0, f: 0, label: '', hasLast: false }];
    var best = all.reduce(function (a, b) { return b.f > a.f || (b.f === a.f && b.n > a.n) ? b : a; });
    var open = all.filter(function (g) { return g.n < g.ids.length; });
    var go = all.filter(function (g) { return g.hasLast; })[0] ||
      (open.length ? open.reduce(function (a, b) { return b.f > a.f ? b : a; }) : best);
    return { best: best, go: go, all: all, many: all.length > 1 };
  }
  function paint() {
    $$('.row[data-vid], .qrow[data-vid]').forEach(function (li) {
      li.classList.toggle('done', isDone(li.dataset.vid));
      li.classList.toggle('now', !!(S.l && S.l.id === li.dataset.vid && !isDone(li.dataset.vid)));
    });
    $$('[data-progress]').forEach(function (el) {
      var t = pick(groups(el.dataset.progress), (el.dataset.labels || '').split('|'));
      var bar = t.best, ids = t.go.ids, n = bar.n;
      var pct = bar.ids.length ? Math.round(n / bar.ids.length * 100) : 0;
      el.style.setProperty('--p', pct + '%');
      var fin = $('[data-finished]', el);
      if (fin) fin.hidden = !(n && n === bar.ids.length);
      var p = $('[data-pct]', el);
      if (p) p.textContent = !n ? '' : (n === bar.ids.length ? 'Finished' : n + ' of ' + bar.ids.length + ' done') +
        (t.many && bar.label ? ' · ' + bar.label : '');
      var r = $('[data-resume]', el) || $('[data-go]', el);
      var any = t.all.some(function (g) { return g.n; });
      if (r && ids.length && (any || t.go.hasLast)) {
        var cur = t.go.hasLast && !isDone(S.l.id) ? S.l.id : ids.filter(function (i) { return !isDone(i); })[0];
        if (cur) {
          var ctx = r.dataset.ctx || '';
          if (r.tagName === 'A') r.href = watchUrl(cur, ctx);
          r.textContent = (n ? 'Continue with ' : 'Resume ') + ordinal(ids.indexOf(cur) + 1, el);
        } else {
          r.textContent = 'Finished. Start again';
        }
      }
    });
    paintLevels();
    var db = $('[data-done]');
    if (db) {
      var id = $('.watch').dataset.vid;
      db.setAttribute('aria-pressed', isDone(id) ? 'true' : 'false');
      $('[data-done-l]', db).textContent = isDone(id) ? 'Done' : 'Mark as done';
    }
  }
  // Courses page: how many books of each level are finished, and which book is up next.
  function paintLevels() {
    var next = null;
    $$('[data-lvl]').forEach(function (lv) {
      var rows = $$('.crow', lv), fin = 0;
      rows.forEach(function (r) {
        var t = pick(groups(r.dataset.progress), []);
        var done = t.best.ids.length && t.best.n === t.best.ids.length;
        r.classList.toggle('fin', !!done);
        r.classList.remove('next');
        if (done) fin++; else if (!next) next = r;
      });
      var c = $('[data-lvl-count]', lv);
      if (c) c.textContent = fin ? fin + ' of ' + rows.length + ' books finished' : rows.length + ' books';
      lv.style.setProperty('--lp', (rows.length ? Math.round(fin / rows.length * 100) : 0) + '%');
    });
    if (next) next.classList.add('next');
  }
  function ordinal(i, el) {
    var w = el.classList.contains('cc') || el.closest('.flag.oxblood') ? 'part ' : (el.closest('.coll-h, .flag.grove') ? 'session ' : 'lesson ');
    return w + i;
  }

  /* ------------------------------------------------------------ continue card (home) */
  var cont = $('[data-continue]');
  if (cont && S.l && S.l.id) {
    fetch(ROOT + 'library.json').then(function (r) { return r.json(); }).then(function (lib) {
      var t = lib.titles[S.l.id];
      if (!t) return;
      var b = lib.books[t[1]];
      cont.innerHTML = '<a href="' + watchUrl(S.l.id, S.l.c) + '"><span class="k">›</span><b>' + esc(t[0]) +
        '</b><small>Continue where you left off' + (b ? ' · ' + esc(b.t) : '') + '</small><span class="go">Continue</span></a>';
      cont.hidden = false;
    }).catch(function () {});
  }

  /* ------------------------------------------------------------ watch page */
  var watch = $('.watch');
  if (watch) {
    var vid = watch.dataset.vid;
    var ctx = location.search.match(/[?&]c=([\w-]+)/);
    ctx = ctx ? '?c=' + ctx[1] : '';
    if (ctx) {
      var hot = $('.ctx[data-ctx="' + ctx + '"]');
      if (hot) { hot.classList.add('hot'); var first = $('.ctx'); if (first && first !== hot) first.parentNode.insertBefore(hot, first); }
    }
    var db = $('[data-done]');
    if (db) db.addEventListener('click', function () { setDone(vid, !isDone(vid)); });

    var box = $('[data-player]');
    var yt = null, timer = null;
    var start = function (at) {
      if (box.classList.contains('on')) { if (yt && yt.seekTo) yt.seekTo(at || 0, true); return; }
      var pos = at != null ? at : (S.p[vid] && !isDone(vid) ? Math.max(0, S.p[vid] - 3) : 0);
      var f = document.createElement('iframe');
      f.src = 'https://www.youtube-nocookie.com/embed/' + vid + '?autoplay=1&rel=0&playsinline=1&enablejsapi=1&start=' + Math.floor(pos) +
        '&origin=' + encodeURIComponent(location.origin);
      f.allow = 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share';
      f.allowFullscreen = true;
      f.title = $('h1').textContent;
      box.appendChild(f);
      box.classList.add('on');
      touch(vid, ctx);
      paint();
      loadApi(function () {
        yt = new window.YT.Player(f, {
          events: {
            onStateChange: function (e) {
              clearInterval(timer);
              if (e.data === 1) timer = setInterval(function () { try { S.p[vid] = Math.floor(yt.getCurrentTime()); save(); } catch (x) {} }, 5000);
              if (e.data === 0) { delete S.p[vid]; setDone(vid, true); var n = $('.ctx.hot [data-next]') || $('[data-next]'); if (n) n.focus(); }
            }
          }
        });
      });
    };
    var pb = $('button.play', box);
    if (pb) pb.addEventListener('click', function () { start(null); });
    else $$('[data-seek]').forEach(function (b) { b.disabled = true; });
    $$('[data-seek]').forEach(function (b) { b.addEventListener('click', function () { start(+b.dataset.seek || 0); window.scrollTo({ top: 0, behavior: 'smooth' }); }); });
    var secs = +watch.dataset.seconds || 0;
    if (S.p[vid] && secs && !isDone(vid)) {
      var m = Math.floor(S.p[vid] / 60);
      $('.player-cap', box).textContent += m ? ' · resume at ' + m + ':' + String(S.p[vid] % 60).padStart(2, '0') : '';
    }
  }
  var apiWaiting = [];
  function loadApi(cb) {
    if (window.YT && window.YT.Player) return cb();
    apiWaiting.push(cb);
    if (apiWaiting.length > 1) return;
    window.onYouTubeIframeAPIReady = function () { apiWaiting.forEach(function (f) { try { f(); } catch (e) {} }); };
    var s = document.createElement('script'); s.src = 'https://www.youtube.com/iframe_api'; s.async = true;
    document.head.appendChild(s);
  }

  /* ------------------------------------------------------------ dawrah view tabs */
  $$('.viewtabs').forEach(function (tl) {
    var tabs = $$('[role=tab]', tl);
    var show = function (t) {
      tabs.forEach(function (x) { var on = x === t; x.setAttribute('aria-selected', on); document.getElementById(x.getAttribute('aria-controls')).hidden = !on; });
      try { localStorage.setItem('goi:view', t.id); } catch (e) {}
    };
    tabs.forEach(function (t) { t.addEventListener('click', function () { show(t); }); });
    tl.addEventListener('keydown', function (e) {
      var i = tabs.indexOf(document.activeElement);
      if (i < 0 || (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft')) return;
      var n = tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length]; n.focus(); show(n);
    });
    try { var v = localStorage.getItem('goi:view'); var t = v && document.getElementById(v); if (t && tabs.indexOf(t) > -1) show(t); } catch (e) {}
  });

  /* ------------------------------------------------------------ books: level filter */
  var lf = $('[data-level-filter]');
  if (lf) lf.addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    $$('button', lf).forEach(function (x) { x.setAttribute('aria-pressed', x === b); });
    var lv = b.dataset.level;
    $$('.cover').forEach(function (s) { s.hidden = !!lv && s.dataset.level !== lv; });
    $$('.shelf-row').forEach(function (r) { r.hidden = !$$('.cover', r).some(function (s) { return !s.hidden; }); });
  });

  /* ------------------------------------------------------------ home: a benefit for today */
  var bdays = $$('[data-bday]');
  if (bdays.length > 1) {
    var day = Math.floor((Date.now() - new Date().getTimezoneOffset() * 60000) / 86400000) % bdays.length;
    bdays.forEach(function (f, i) { f.hidden = i !== day; });
  }

  /* ------------------------------------------------------------ questions: filter */
  var qf = $('[data-qfilter]');
  if (qf) {
    var rows = $$('.qrow'), cnt = $('[data-qcount]'), empty = $('[data-qempty]');
    var run = function () {
      var words = fold(qf.value).split(/\s+/).filter(Boolean), shown = 0;
      rows.forEach(function (r) { var t = r.dataset.t || r._t || (r._t = fold(r.textContent)), ok = words.every(function (w) { return t.indexOf(w) > -1; }); r.hidden = !ok; if (ok) shown++; });
      $$('.sub').forEach(function (s) { s.hidden = !$$('.qrow', s).some(function (r) { return !r.hidden; }); });
      $$('.topic').forEach(function (s) { s.hidden = !$$('.qrow', s).some(function (r) { return !r.hidden; }); });
      cnt.textContent = words.length ? shown + ' match' + (shown === 1 ? '' : 'es') : '';
      empty.hidden = shown > 0;
    };
    // Long subtopics start folded at 12 answers; filtering searches all of them.
    $$('.qrows').forEach(function (ul) {
      var lis = $$('.qrow', ul); if (lis.length <= 14) return;
      ul.classList.add('folded');
      var b = document.createElement('button'); b.type = 'button'; b.className = 'more'; b.textContent = 'Show all ' + lis.length;
      b.addEventListener('click', function () { ul.classList.remove('folded'); b.remove(); });
      ul.after(b);
    });
    qf.addEventListener('input', function () { document.body.classList.toggle('filtering', !!qf.value.trim()); });
    qf.addEventListener('input', run);
    var pre = new URLSearchParams(location.search).get('q'); if (pre) { qf.value = pre; run(); }
  }

  /* ------------------------------------------------------------ archive search */
  var results = $('[data-results]');
  if (results) archive(results);
  function archive(out) {
    var form = $('[data-archive-form]'), input = $('#aq'), count = $('[data-count]');
    var FMT = { lesson: 'Full lessons', dawrah: 'Dawrah sessions', answer: 'Q&A answers', lecture: 'Lectures', benefit: 'Benefits', short: 'Shorts', post: 'Written answer', other: 'Other' };
    var params = new URLSearchParams(location.search);
    input.value = params.get('q') || '';
    var sel = { f: [], s: [], l: [] };
    ['f', 's', 'l'].forEach(function (k) { var v = params.get(k); if (v) sel[k] = v.split(','); });
    if (!params.get('f')) sel.f = $$('[data-f=f][aria-pressed=true]').map(function (b) { return b.dataset.v; });
    var docs = [], ms = null, byId = {};
    count.textContent = 'Loading the library…';
    fetch(ROOT + 'search-index.json').then(function (r) { return r.json(); }).then(function (d) {
      docs = d; d.forEach(function (x) { byId[x.i] = x; });
      ms = new window.MiniSearch({
        idField: 'i', fields: ['t', 'bt', 'al', 'tp', 'c', 'ar', 'en', 'a', 'x'],
        processTerm: function (t) { var f = fold(t); return f.length > 1 || /[\u0600-\u06FF]/.test(f) ? f : null; },
        searchOptions: { prefix: true, fuzzy: 0.2, boost: { t: 2, bt: 3, al: 2, ar: 2, en: 1.5, x: 0.6 }, combineWith: 'AND' }
      });
      ms.addAll(d);
      syncChips(); render();
      // The Ustadh's written answers from X come in their own file and join the results when they arrive.
      fetch(ROOT + 'posts-index.json').then(function (r) { return r.json(); }).then(function (p) {
        p.forEach(function (x) { byId[x.i] = x; });
        docs = docs.concat(p); ms.addAll(p); render();
      }).catch(function () {});
    }).catch(function () { count.textContent = 'The search index did not load. Try again in a moment.'; });

    function syncChips() {
      $$('[data-f]').forEach(function (b) { b.setAttribute('aria-pressed', sel[b.dataset.f].indexOf(b.dataset.v) > -1); });
    }
    $$('[data-f]').forEach(function (b) {
      b.addEventListener('click', function () {
        var k = b.dataset.f, v = b.dataset.v, a = sel[k], i = a.indexOf(v);
        if (i > -1) a.splice(i, 1); else a.push(v);
        syncChips(); render();
      });
    });
    var t; input.addEventListener('input', function () { clearTimeout(t); t = setTimeout(render, 90); });
    form.addEventListener('submit', function (e) { e.preventDefault(); render(); });

    function lenOk(d) {
      if (!sel.l.length) return true;
      var m = (d.d || 0) / 60;
      return sel.l.some(function (k) { return k === 's' ? m < 5 : k === 'm' ? m >= 5 && m <= 30 : m > 30; });
    }
    function keep(d) {
      if (d.k) return !sel.s.length || sel.s.indexOf(d.s) > -1;
      if (sel.f.length && sel.f.indexOf(d.f) < 0) return false;
      if (sel.s.length && sel.s.indexOf(d.s) < 0) return false;
      if (d.lg && !input.value) return false;
      return lenOk(d);
    }
    function render() {
      if (!ms) return;
      var q = input.value.trim();
      var p = new URLSearchParams();
      if (q) p.set('q', q);
      ['f', 's', 'l'].forEach(function (k) { if (sel[k].length) p.set(k, sel[k].join(',')); });
      history.replaceState(null, '', location.pathname + (p.toString() ? '?' + p : ''));
      var hits = q ? ms.search(q).map(function (r) { return byId[r.id]; }) : docs.filter(function (d) { return !d.k; });
      if (q && !hits.length) hits = ms.search(q, { combineWith: 'OR' }).map(function (r) { return byId[r.id]; });
      hits = hits.filter(keep);
      var books = hits.filter(function (d) { return d.k; });
      var vids = hits.filter(function (d) { return !d.k; });
      var groups = {}, order = [];
      vids.forEach(function (d) {
        var g = d.bt || d.c || (d.f === 'short' ? 'Short answers' : d.f === 'post' ? 'Written answers' : 'Other videos');
        if (!groups[g]) { groups[g] = []; order.push(g); }
        groups[g].push(d);
      });
      if (!q) order.sort(function (a, b) { return groups[b].length - groups[a].length; });
      order.forEach(function (g) { groups[g].sort(function (a, b) { return (a.n || 999) - (b.n || 999); }); });
      count.textContent = vids.length + ' result' + (vids.length === 1 ? '' : 's') + (q ? ' match “' + q + '”' : '') + (order.length ? ' in ' + order.length + ' group' + (order.length === 1 ? '' : 's') : '');
      var html = '';
      if (books.length) {
        html += '<div class="hit-books">' + books.map(function (b) {
          var url = b.k === 'book' ? ROOT + 'books/' + b.i.slice(2) + '/' + IX : ROOT + b.u + IX;
          return '<a class="hit-book" href="' + url + '"><span>' + (b.k === 'book' ? 'Book' : 'Course') + '</span><b>' + esc(b.t) + '</b><span>' +
            esc([b.en, b.a].filter(Boolean).join(' · ')) + (b.n ? ' · ' + b.n + ' lessons' : '') + '</span></a>';
        }).join('') + '</div>';
      }
      html += order.slice(0, 60).map(function (g) {
        var list = groups[g], first = list.slice(0, 6);
        var link = list[0].b ? ROOT + 'books/' + list[0].b + '/' + IX : '';
        return '<section class="rgroup"><h2>' + (link ? '<a href="' + link + '">' + esc(g) + '</a>' : esc(g)) + '<span>' + list.length + '</span></h2><ol class="rows" data-g="' + esc(g) + '">' +
          first.map(rowHtml).join('') + '</ol>' + (list.length > 6 ? '<button type="button" class="more" data-more="' + esc(g) + '">Show all ' + list.length + '</button>' : '') + '</section>';
      }).join('');
      if (!hits.length) html = '<p class="empty">Nothing matches. Try one word, or another spelling: tawhid, usool, sadi all work.</p>';
      out.innerHTML = html;
      $$('[data-more]', out).forEach(function (b) {
        b.addEventListener('click', function () {
          var ol = b.previousElementSibling; ol.innerHTML = groups[b.dataset.more].map(rowHtml).join(''); b.remove(); paint();
        });
      });
      paint();
    }
    function rowHtml(d) {
      if (d.f === 'post') {
        var parts = d.u.split('#'), purl = ROOT + parts[0] + IX + (parts[1] ? '#' + parts[1] : '');
        return '<li class="row prow"><a href="' + purl + '"><span class="num"></span><span class="rt">' + esc(d.t) +
          '<small>' + esc(['Written answer', d.tp].filter(Boolean).join(' · ')) + '</small></span><span class="dur"></span><span></span></a></li>';
      }
      var href = IX && d.f === 'short' ? 'https://www.youtube.com/shorts/' + d.i : watchUrl(d.i);
      var m = Math.floor((d.d || 0) / 60), s = (d.d || 0) % 60, h = Math.floor(m / 60);
      var dur = d.d ? (h ? h + ':' + String(m % 60).padStart(2, '0') + ':' : m + ':') + String(s).padStart(2, '0') : '';
      var meta = [FMT[d.f], d.tp].filter(Boolean).join(' · ');
      return '<li class="row" data-vid="' + esc(d.i) + '"><a href="' + href + '"><span class="num">' + esc(d.n || '') + '</span><span class="rt">' + esc(d.t) +
        '<small>' + esc(meta) + '</small></span><span class="dur">' + dur + '</span><span class="tick" aria-hidden="true"></span></a></li>';
    }
  }

  /* ------------------------------------------------------------ my study */
  var mine = $('[data-mine]');
  if (mine) {
    fetch(ROOT + 'library.json').then(function (r) { return r.json(); }).then(function (lib) {
      var touched = function (ids) { return ids.some(function (i) { return S.d[i] || S.p[i] || (S.h || []).indexOf(i) > -1; }); };
      var rows = [];
      Object.keys(lib.colls).forEach(function (k) { var c = lib.colls[k]; if (touched(c.ids)) rows.push({ t: c.t, ids: c.ids, u: ROOT + c.u + IX, tint: '#6e1f1d' }); });
      Object.keys(lib.books).forEach(function (k) {
        var b = lib.books[k], every = [].concat.apply([], b.g);
        if (every.length && touched(every)) {
          var t = pick(b.g, b.gl);
          rows.push({ t: b.t, ar: b.ar, ids: t.best.ids, sub: t.many ? t.best.label : '', u: ROOT + 'books/' + k + '/' + IX, tint: b.tint });
        }
      });
      if (rows.length) {
        mine.innerHTML = '<ul class="mine-list">' + rows.map(function (r) {
          var n = r.ids.filter(isDone).length, pct = Math.round(n / r.ids.length * 100);
          return '<li><a href="' + r.u + '" style="--tint:' + esc(r.tint || '') + ';--p:' + pct + '%"><span class="sw"></span><span><b>' + esc(r.t) + '</b><small>' + (n === r.ids.length ? 'Finished' : n + ' of ' + r.ids.length + ' done') + (r.sub ? ' · ' + esc(r.sub) : '') + '</small></span><span class="bar"><i></i></span></a></li>';
        }).join('') + '</ul>';
      }
      var hist = (S.h || []).filter(function (i) { return lib.titles[i]; }).slice(0, 12);
      if (hist.length) {
        mine.innerHTML += '<h2 class="h2" style="margin-top:40px">Recently opened</h2><ol class="rows">' + hist.map(function (i) {
          return '<li class="row" data-vid="' + i + '"><a href="' + watchUrl(i) + '"><span class="num"></span><span class="rt">' + esc(lib.titles[i][0]) + '</span><span class="dur"></span><span class="tick" aria-hidden="true"></span></a></li>';
        }).join('') + '</ol>';
      }
      paint();
    }).catch(function () {});
    var code = $('#synccode'), msg = $('[data-syncmsg]');
    if (code) code.value = btoa(unescape(encodeURIComponent(JSON.stringify({ d: S.d, p: S.p, l: S.l, h: S.h }))));
    var cp = $('[data-copy]');
    if (cp) cp.addEventListener('click', function () {
      code.select();
      (navigator.clipboard ? navigator.clipboard.writeText(code.value) : Promise.reject()).then(function () { msg.textContent = 'Copied.'; })
        .catch(function () { try { document.execCommand('copy'); msg.textContent = 'Copied.'; } catch (e) { msg.textContent = 'Select the code and copy it.'; } });
    });
    var im = $('[data-import]');
    if (im) im.addEventListener('click', function () {
      try {
        var o = JSON.parse(decodeURIComponent(escape(atob($('#syncin').value.trim()))));
        S.d = Object.assign({}, S.d, o.d || {}); S.p = Object.assign({}, S.p, o.p || {}); S.l = o.l || S.l; S.h = o.h || S.h;
        save(); msg.textContent = 'Loaded. Your progress from the other device is here now.'; setTimeout(function () { location.reload(); }, 900);
      } catch (e) { msg.textContent = 'That code did not work. Copy it again from the other device.'; }
    });
  }

  paint();
})();
