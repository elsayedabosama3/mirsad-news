/* ============================================================================
   شاشة الاقتصاد التفاعلية — كروت البورصة والذهب بتفتح شيت تفاصيل + رسم بياني.
   المصادر: data/egx.json (خدمة البورصة المصرية getIndexChartData الرسمية)
            data/gold.json (جولد بيليون + تأكيد جراماتي)
            data/gold-history.json (عيّنة كل ساعة، ٣٠ يوم، من غير أي تقدير)
   مفيش أي رقم بيتحسب هنا غير الفروق بين قراءتين مقروءتين.
   ============================================================================ */
(function () {
  var RAW = (window.RAW || '');
  var PREV_KEY = 'rmECONprev';
  var REFRESH_MS = 5 * 60 * 1000;

  function money(n) { return n == null ? '—' : Number(n).toLocaleString('en-US'); }
  function fmt2(n) { return n == null ? '—' : Number(n).toLocaleString('en-US', { maximumFractionDigits: 2, minimumFractionDigits: 2 }); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]; }); }
  function clock(iso) { try { return new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }); } catch (e) { return String(iso || ''); } }
  function since(iso) {
    var t = Date.parse(iso || '');
    if (!t) return '';
    var m = Math.round((Date.now() - t) / 60000);
    if (m < 1) return 'دلوقتي';
    if (m < 60) return 'من ' + m + ' دقيقة';
    var h = Math.round(m / 60);
    if (h < 24) return 'من ' + h + ' ساعة';
    return 'من ' + Math.round(h / 24) + ' يوم';
  }

  function prevStore() { try { return JSON.parse(localStorage.getItem(PREV_KEY) || '{}') || {}; } catch (e) { return {}; } }
  function rememberPrev(kind, key, value, at) {
    if (value == null) return;
    var s = prevStore();
    s[kind] = s[kind] || {};
    var cur = s[kind][key];
    if (!cur || cur.v !== value) { s[kind][key] = { v: value, at: at || Date.now() }; }
    try { localStorage.setItem(PREV_KEY, JSON.stringify(s)); } catch (e) { }
  }
  function diffVs(kind, key, value) {
    var s = prevStore(), cur = (s[kind] || {})[key];
    if (!cur || cur.v == null || value == null) return null;
    var d = value - cur.v;
    return { d: d, pct: cur.v ? (d / cur.v * 100) : null, at: cur.at };
  }

  /* ---------- رسم SVG بسيط بدون أي مكتبة ---------- */
  function chart(points, opts) {
    opts = opts || {};
    var vals = points.map(function (p) { return p.v; });
    if (vals.length < 2) return '';
    var w = 320, h = 130, pad = 6;
    var min = Math.min.apply(null, vals), max = Math.max.apply(null, vals);
    if (min === max) { min = min - 1; max = max + 1; }
    var xs = function (i) { return pad + (i * (w - pad * 2)) / (points.length - 1); };
    var ys = function (v) { return h - pad - ((v - min) / (max - min)) * (h - pad * 2); };
    var line = points.map(function (p, i) { return (i ? 'L' : 'M') + xs(i).toFixed(1) + ' ' + ys(p.v).toFixed(1); }).join(' ');
    var area = line + ' L' + xs(points.length - 1).toFixed(1) + ' ' + (h - pad) + ' L' + xs(0).toFixed(1) + ' ' + (h - pad) + ' Z';
    var up = vals[vals.length - 1] >= vals[0];
    var stroke = up ? 'var(--success)' : 'var(--danger)';
    var fill = up ? 'rgba(24,128,56,.14)' : 'rgba(200,16,46,.14)';
    var t0 = opts.t0 || '', t1 = opts.t1 || '';
    return '<div class="ecchart"><svg viewBox="0 0 ' + w + ' ' + h + '" role="img" aria-label="' + esc(opts.label || 'رسم بياني') + '">'
      + '<path d="' + area + '" fill="' + fill + '"></path>'
      + '<path d="' + line + '" fill="none" stroke="' + stroke + '" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"></path>'
      + '<circle cx="' + xs(points.length - 1).toFixed(1) + '" cy="' + ys(vals[vals.length - 1]).toFixed(1) + '" r="3" fill="' + stroke + '"></circle>'
      + '</svg><div class="ecaxis"><small>' + esc(t0) + '</small><small class="rng">' + esc(fmt2(min)) + ' – ' + esc(fmt2(max)) + '</small><small>' + esc(t1) + '</small></div></div>';
  }

  function emptyChart(msg) { return '<div class="ecnochart"><b>لسه بنجمع البيانات</b><p>' + esc(msg) + '</p></div>'; }

  function openSheet(title, html) {
    if (typeof sheet === 'function') sheet('<div class="art ecsheet"><div class="bar"><button onclick="closeSheet()">رجوع</button></div>' + html + '</div>');
  }

  /* ---------- البورصة ---------- */
  function egxData() { try { return window.EGX || JSON.parse(localStorage.getItem('rmEGX') || 'null'); } catch (e) { return window.EGX; } }

  function openIndex(label) {
    var d = egxData();
    if (!d || !d.indices) return;
    var key = null;
    Object.keys(d.indices).forEach(function (k) {
      var x = d.indices[k];
      if ((x.name || k).toUpperCase() === String(label).toUpperCase()) key = k;
    });
    if (!key) return;
    var x = d.indices[key] || {};
    var vs = diffVs('ix', key, x.value);
    var chg = x.changePct;
    var cls = chg > 0 ? 'up' : (chg < 0 ? 'dn' : '');
    var chartHtml = (Array.isArray(x.chart) && x.chart.length > 1)
      ? chart(x.chart.map(function (p) { return { t: p[0], v: p[1] }; }), { label: x.name, t0: clock(x.chart[0][0]), t1: clock(x.chart[x.chart.length - 1][0]) })
      : emptyChart('الرسم بيبان بعد ما البورصة ترجّع سلسلة اليوم من خدمتها الرسمية.');
    var cross = x.crossCheck && x.crossCheck.value != null
      ? '<div class="ecrow"><small>مطابقة مستقلة (TradingView)</small><b dir="ltr">' + fmt2(x.crossCheck.value) + ' · فرق ' + fmt2(x.crossCheck.diffPct) + '%</b></div>' : '';
    openSheet(x.name || key, ''
      + '<span class="tg">مؤشر بورصة</span><h2>' + esc(x.name || key) + '</h2>'
      + '<div class="ecbig"><b dir="ltr">' + fmt2(x.value) + '</b><small class="' + cls + '" dir="ltr">' + (chg == null ? '—' : (chg > 0 ? '+' : '') + fmt2(chg) + '%') + '</small><small>عن إقفال أمس</small></div>'
      + chartHtml
      + '<div class="ecrows">'
      + '<div class="ecrow"><small>الفرق عن آخر قراءة</small><b dir="ltr">' + (vs ? (vs.d > 0 ? '+' : '') + fmt2(vs.d) + ' (' + (vs.pct > 0 ? '+' : '') + fmt2(vs.pct) + '%)' : '—') + '</b></div>'
      + '<div class="ecrow"><small>إقفال أمس</small><b dir="ltr">' + fmt2(x.prevClose) + '</b></div>'
      + '<div class="ecrow"><small>أعلى / أقل اليوم</small><b dir="ltr">' + fmt2(x.high) + ' / ' + fmt2(x.low) + '</b></div>'
      + '<div class="ecrow"><small>آخر تحديث</small><b>' + clock(x.readAt || d.updatedAt) + ' · ' + since(x.readAt || d.updatedAt) + '</b></div>'
      + '<div class="ecrow"><small>الجلسة</small><b>' + esc(x.session || (d.session || {}).label || '') + (x.live ? ' · جارية' : '') + '</b></div>'
      + cross
      + '<div class="ecrow"><small>المصدر</small><b>' + (x.source ? '<a href="' + esc(x.source) + '" target="_blank" rel="noopener">خدمة البورصة المصرية الرسمية</a>' : 'البورصة المصرية') + '</b></div>'
      + '</div>'
      + '<small class="ecnote">الأرقام من خدمة getIndexChartData الرسمية. أي رقم مش متاح بيتكتب «—»، ومفيش تقديرات.</small>');
  }

  /* ---------- الذهب ---------- */
  function goldData() { try { return window.GOLD || JSON.parse(localStorage.getItem('rmGOLD') || 'null'); } catch (e) { return window.GOLD; } }
  var goldHist = null;
  function loadHistory(cb) {
    if (goldHist) return cb(goldHist);
    fetch(RAW + 'data/gold-history.json?t=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { goldHist = (j && Array.isArray(j.points)) ? j : { points: [] }; cb(goldHist); })
      .catch(function () { goldHist = { points: [] }; cb(goldHist); });
  }

  function goldValue(d, key) {
    if (key === 'pound') return (d.pound && d.pound.sell) != null ? d.pound.sell : d.goldPound;
    var det = (d.details || {})[key];
    if (det && det.sell != null) return det.sell;
    return d['gold' + key];
  }

  function openGold(label) {
    var d = goldData();
    if (!d) return;
    var key = /جنيه/.test(label) ? 'pound' : (String(label).match(/\d+/) || [''])[0];
    if (!key) return;
    var value = goldValue(d, key);
    var title = key === 'pound' ? 'الجنيه الذهب' : 'عيار ' + key;
    var vs = diffVs('gold', key, value);
    rememberPrev('gold', key, value, d.updated);

    var confirmed = d.confirmed === true;
    var confLine = confirmed
      ? '<span class="gconf ok">مؤكد من مصدرين</span>'
      : '<span class="gconf bad">مصدر واحد — السعر مش مؤكد</span>';
    var by = (d.confirmed_by || []).join(' · ') || '—';

    var karat = key === 'pound' ? null : Number(key);
    loadHistory(function (h) {
      var pts = (h.points || []).filter(function (p) { return p['gold' + key] != null || (key === 'pound' && p.goldPound != null); })
        .map(function (p) { return { t: p.at, v: key === 'pound' ? p.goldPound : p['gold' + key] }; });
      var yesterday = null;
      if (pts.length) {
        var dayAgo = Date.now() - 24 * 3600 * 1000, best = null;
        pts.forEach(function (p) { if (p.t <= dayAgo) best = p; });
        yesterday = best;
      }
      var chartHtml = pts.length > 1
        ? chart(pts.map(function (p) { return { t: p.t, v: p.v }; }), { label: title, t0: clock(pts[0].t), t1: clock(pts[pts.length - 1].t) })
        : emptyChart('بنضيف قراءة كل ساعة من القراءات المسجّلة، والرسم بيظهر أول ما يبقى عندنا نقطتين على الأقل.');

      openSheet(title, ''
        + '<span class="tg">ذهب محلي</span><h2>' + esc(title) + '</h2>'
        + '<div class="ecbig"><b dir="ltr">' + money(value) + '</b><small>جنيه' + (key === 'pound' ? '' : ' / جرام') + '</small></div>'
        + chartHtml
        + '<div class="ecrows">'
        + '<div class="ecrow"><small>الفرق عن آخر قراءة</small><b dir="ltr">' + (vs ? (vs.d > 0 ? '+' : '') + money(Math.round(vs.d)) + ' (' + (vs.pct > 0 ? '+' : '') + fmt2(vs.pct) + '%)' : '—') + '</b></div>'
        + '<div class="ecrow"><small>الفرق عن أمس</small><b dir="ltr">' + (yesterday ? ((value - yesterday.v) > 0 ? '+' : '') + money(Math.round(value - yesterday.v)) + ' (' + fmt2((value - yesterday.v) / yesterday.v * 100) + '%)' : '—') + '</b></div>'
        + '<div class="ecrow"><small>آخر قراءة</small><b>' + clock(d.checkedAt || d.updatedAt) + ' · ' + since(d.checkedAt || d.updatedAt) + '</b></div>'
        + '<div class="ecrow"><small>آخر تغيير للسعر</small><b>' + clock(d.updatedAt) + ' · ' + since(d.updatedAt) + '</b></div>'
        + '<div class="ecrow"><small>حالة التأكيد</small><b>' + confLine + '<br><small>اتأكد من: ' + esc(by) + (d.check ? ' · ' + esc(d.check) : '') + '</small></b></div>'
        + '<div class="ecrow"><small>المصدر</small><b>' + esc(d.price_source || 'goldbullioneg') + ' · تأكيد: جراماتي</b></div>'
        + (karat && karat !== 24 ? '<div class="ecrow"><small>ملاحظة</small><b>العيار ده محسوب من عيار ٢٤ × النقاء، مش سعر مقروء.</b></div>' : '')
        + '</div>'
        + '<small class="ecnote">مفيش أي رقم مقدّر: السعر من قراءة مباشرة، والتأكيد لما مصدرين يتفقوا في حدود ٠.٥٪.</small>');
    });
  }

  /* ---------- مؤشر «آخر قراءة» + تحديث تلقائي ---------- */
  function chip() {
    var d = egxData(), g = goldData();
    var at = (d && d.updatedAt) || (g && (g.checkedAt || g.updatedAt)) || '';
    if (!at) return '';
    return '<span class="econ-live"><i></i>آخر قراءة ' + clock(at) + ' · ' + since(at) + '</span>';
  }
  function paintChips() {
    var notes = document.querySelectorAll('.egxnote');
    for (var i = 0; i < notes.length; i++) {
      var host = notes[i].parentNode;
      if (!host || host.querySelector('.econ-live')) continue;
      var span = document.createElement('span');
      span.innerHTML = chip();
      if (span.firstChild) host.appendChild(span.firstChild);
    }
  }
  function refresh() {
    if (document.hidden) return;
    var sh = document.getElementById('sh');
    if (sh && sh.className) return; // فيه شيت مفتوح — مش هنعيد الرسم تحته
    if (typeof window.egxLoad === 'function') window.egxLoad();
    if (typeof window.goldLoad === 'function') window.goldLoad();
  }

  document.addEventListener('click', function (e) {
    var t = e.target;
    var card = t && t.closest ? t.closest('.egxc,.gdc') : null;
    if (!card) return;
    var small = card.querySelector('small');
    var label = small ? small.textContent.trim() : '';
    if (card.classList.contains('egxc')) openIndex(label); else openGold(label);
  }, false);

  setInterval(paintChips, 20000);
  setInterval(refresh, REFRESH_MS);
  setInterval(paintChips, 1000 * 60);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', paintChips); else paintChips();
  setTimeout(paintChips, 1200);
})();
