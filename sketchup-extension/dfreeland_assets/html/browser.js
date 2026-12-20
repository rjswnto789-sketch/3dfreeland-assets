/* 3DFreeland Free 3D Assets — SketchUp HtmlDialog browser UI
 * Pure catalog/search helpers are exported for Node unit tests (module.exports).
 * No external libraries, no CDN dependencies — works inside SketchUp's CEF.
 */
(function (global) {
  'use strict';

  var THUMB_BASE = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/catalog/thumbs-jpg/';
  var PAGE_SIZE = 48;

  // ---------------------------------------------------------------------------
  //  Pure helpers (shared logic mirrored from api_client.rb)
  // ---------------------------------------------------------------------------
  function hashOf(v) { return v && typeof v === 'object' && !Array.isArray(v) ? v : {}; }
  function arr(v) { return Array.isArray(v) ? v : []; }
  function str(v, d) {
    if (typeof v === 'string') { return v; }
    if (v === null || v === undefined) { return d === undefined ? '' : d; }
    return String(v);
  }
  function toInt(v) {
    var n = Number(v);
    return isFinite(n) ? Math.round(n) : 0;
  }
  function toFloat(v) {
    var n = Number(v);
    return isFinite(n) ? n : 0;
  }
  function safeId(v) {
    var out = str(v, '').replace(/[^A-Za-z0-9._-]/g, '_');
    return out || 'asset';
  }
  function thumbUrl(id) { return THUMB_BASE + safeId(id) + '.jpg'; }

  function githubFiles(asset) {
    return arr(hashOf(hashOf(asset).download).github_files).filter(function (f) {
      return f && typeof f === 'object' && str(f.url, '').trim() !== '';
    });
  }
  function findFile(asset, format) {
    var want = str(format, '').toUpperCase();
    var files = githubFiles(asset);
    for (var i = 0; i < files.length; i++) {
      if (str(files[i].format, '').toUpperCase() === want) { return files[i]; }
    }
    return null;
  }
  function hasWebGlb(asset) {
    return str(hashOf(hashOf(asset).download).web_glb_url, '').trim() !== '';
  }

  // Ordered import plans (identical to Ruby Catalog.import_plans).
  function importPlans(asset) {
    var plans = [];
    if (!asset || typeof asset !== 'object') { return plans; }
    var obj = findFile(asset, 'OBJ');
    if (obj) {
      var fmts = ['OBJ'];
      if (findFile(asset, 'MTL')) { fmts.push('MTL'); }
      if (findFile(asset, 'TEXTURE_2K')) { fmts.push('TEXTURE_2K'); }
      plans.push({ kind: 'obj', label: 'OBJ + MTL + 2K 텍스처', formats: fmts });
    }
    if (findFile(asset, 'DAE')) { plans.push({ kind: 'dae', label: 'COLLADA (DAE)', formats: ['DAE'] }); }
    if (findFile(asset, 'STL')) { plans.push({ kind: 'stl', label: 'STL (지오메트리만)', formats: ['STL'] }); }
    if (findFile(asset, 'GLB')) {
      plans.push({ kind: 'glb', label: 'GLB (SketchUp 2024+)', formats: ['GLB'] });
    } else if (hasWebGlb(asset)) {
      plans.push({ kind: 'glb', label: 'GLB 웹 배포본 (SketchUp 2024+)', formats: ['GLB'] });
    }
    if (findFile(asset, 'COMPLETE')) {
      plans.push({ kind: 'zip', label: '통합 ZIP (OBJ/STL 자동 추출)', formats: ['ZIP'] });
    }
    return plans;
  }

  function formatList(asset) {
    var fmts = arr(hashOf(hashOf(asset).formats).list).map(function (f) { return String(f); });
    arr(hashOf(hashOf(asset).formats).extras).forEach(function (f) {
      f = String(f);
      if (f && f !== 'COMPLETE' && fmts.indexOf(f) < 0) { fmts.push(f); }
    });
    return fmts;
  }

  function pageUrlOf(asset) {
    var u = str(hashOf(hashOf(asset).download).page_url, '').trim();
    if (u) { return u; }
    return 'https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/model/' + safeId(hashOf(asset).id);
  }

  function attributionOf(asset) {
    var t = hashOf(asset.titles);
    var lic = hashOf(asset.license);
    var author = str(asset.author, '최건주 (3DFreeland)');
    var licId = str(lic.id, 'CC BY 4.0');
    var licUrl = str(lic.url, 'https://creativecommons.org/licenses/by/4.0/');
    return '"' + str(t.ko, str(asset.id, '')) + '" (' + str(t.en, '') + ') by ' + author + ' / 3DFreeland — ' +
      'License: ' + licId + ' (' + licUrl + '). Source: ' + pageUrlOf(asset);
  }

  function summaryOf(asset) {
    var a = hashOf(asset);
    var t = hashOf(a.titles);
    var cat = hashOf(a.category);
    var sp = hashOf(a.specs);
    var lic = hashOf(a.license);
    var dm = hashOf(sp.dimensions_m);
    var desc = hashOf(a.descriptions);
    var id = str(a.id, '');
    var x = toFloat(dm.x), y = toFloat(dm.y), z = toFloat(dm.z);
    var dims = (x > 0 && y > 0 && z > 0) ? (x.toFixed(2) + ' × ' + y.toFixed(2) + ' × ' + z.toFixed(2) + ' m') : '-';
    var plans = importPlans(a);
    return {
      id: id,
      title_ko: str(t.ko, ''),
      title_en: str(t.en, ''),
      category_id: str(cat.id, ''),
      category_ko: str(cat.ko, ''),
      category_en: str(cat.en, ''),
      triangles: toInt(sp.triangles),
      meshes: toInt(sp.meshes),
      materials: toInt(sp.materials),
      dimensions_m: { x: x, y: y, z: z },
      dimensions_text: dims,
      texture_resolution: str(sp.texture_resolution, '-'),
      texture_sets_count: toInt(sp.texture_sets_count),
      formats: formatList(a),
      license_id: str(lic.id, 'CC BY 4.0'),
      license_url: str(lic.url, 'https://creativecommons.org/licenses/by/4.0/'),
      attribution: attributionOf(a),
      author: str(a.author, '최건주 (3DFreeland)'),
      page_url: pageUrlOf(a),
      thumb_url: thumbUrl(id),
      description_ko: str(desc.ko, ''),
      description_en: str(desc.en, ''),
      quality: toInt(hashOf(a.quality).score),
      updated_at: str(a.updated_at, ''),
      has_release: githubFiles(a).length > 0,
      importable: plans.length > 0,
      import_plans: plans
    };
  }

  function categoriesOf(assets) {
    var counts = {};
    var derived = {};
    var order = [];
    arr(assets).forEach(function (a) {
      var cat = hashOf(hashOf(a).category);
      var cid = str(cat.id, '');
      if (!cid) { return; }
      if (!counts[cid]) { counts[cid] = 0; order.push(cid); }
      counts[cid] += 1;
      if (!derived[cid]) {
        derived[cid] = { id: cid, ko: str(cat.ko, cid), en: str(cat.en, cid), count: 0 };
      }
    });
    order.sort(function (a, b) { return counts[b] - counts[a] || (a < b ? -1 : 1); });
    return order.map(function (cid) {
      var e = derived[cid];
      e.count = counts[cid];
      return e;
    });
  }

  // Keyword (Korean/English, AND across tokens) + category + sort search.
  function searchAssets(assets, query, categoryId, sortMode) {
    var q = str(query, '').trim().toLowerCase();
    var tokens = q ? q.split(/\s+/).map(function (t) {
      return t.replace(/^,+/, '').replace(/,+$/, '');
    }).filter(function (t) { return t.length > 0; }) : [];
    var filter = str(categoryId, '').trim().toLowerCase();
    if (filter === 'all' || filter === '전체' || filter === '*') { filter = ''; }

    var ranked = [];
    arr(assets).forEach(function (a) {
      if (!a || typeof a !== 'object') { return; }
      var cat = hashOf(a.category);
      if (filter) {
        var matched = ['id', 'ko', 'en'].some(function (k) {
          return str(cat[k], '').toLowerCase() === filter;
        });
        if (!matched) { return; }
      }
      var sp = hashOf(a.specs);
      var t = hashOf(a.titles);
      var ko = str(t.ko, ''), en = str(t.en, '');
      var d = hashOf(a.descriptions);
      var tags = arr(a.tags);
      var hayTitle = [ko, en, str(a.id, '')].join(' ').toLowerCase();
      var hayTags = tags.map(function (v) { return String(v).toLowerCase(); }).join(' ');
      var hayCat = [str(cat.id, ''), str(cat.ko, ''), str(cat.en, '')].join(' ').toLowerCase();
      var hayDesc = [str(d.ko, ''), str(d.en, '')].join(' ').toLowerCase();
      var score = 0;
      if (!tokens.length) {
        score = 1;
      } else {
        for (var i = 0; i < tokens.length; i++) {
          var tk = tokens[i];
          if (hayTitle.indexOf(tk) >= 0) { score += 10; }
          else if (hayTags.indexOf(tk) >= 0) { score += 6; }
          else if (hayCat.indexOf(tk) >= 0) { score += 5; }
          else if (hayDesc.indexOf(tk) >= 0) { score += 2; }
          else { return; }
        }
        if (hayTitle.indexOf(q) >= 0) { score += 8; }
        if (q === ko.toLowerCase() || q === en.toLowerCase()) { score += 10; }
        if (tags.some(function (tg) { return String(tg).toLowerCase() === q; })) { score += 4; }
      }
      ranked.push({
        score: score,
        tri: toInt(sp.triangles),
        quality: toInt(hashOf(a.quality).score),
        name: ko || en,
        updated: str(a.updated_at, ''),
        id: str(a.id, ''),
        asset: a
      });
    });

    var keys;
    switch (sortMode) {
      case 'triangles_asc': keys = [['tri', 1], ['score', -1]]; break;
      case 'triangles_desc': keys = [['tri', -1], ['score', -1]]; break;
      case 'name': keys = [['name', 1]]; break;
      case 'quality': keys = [['quality', -1], ['tri', -1]]; break;
      case 'newest': keys = [['updated', -1], ['score', -1]]; break;
      default: keys = [['score', -1], ['quality', -1], ['tri', -1]];
    }
    ranked.sort(function (x, y) {
      for (var i = 0; i < keys.length; i++) {
        var f = keys[i][0], dir = keys[i][1];
        var a = x[f], b = y[f];
        var c = 0;
        if (typeof a === 'number' && typeof b === 'number') { c = a === b ? 0 : (a < b ? -1 : 1); }
        else { a = String(a); b = String(b); c = a === b ? 0 : (a < b ? -1 : 1); }
        if (c !== 0) { return dir === 1 ? c : -c; }
      }
      return x.id < y.id ? -1 : (x.id > y.id ? 1 : 0);
    });
    return ranked.map(function (r) { return r.asset; });
  }

  var pure = {
    searchAssets: searchAssets,
    categoriesOf: categoriesOf,
    summaryOf: summaryOf,
    importPlans: importPlans,
    attributionOf: attributionOf,
    thumbUrl: thumbUrl,
    formatList: formatList
  };
  if (typeof module !== 'undefined' && module.exports) { module.exports = pure; }
  if (typeof document === 'undefined') { return; } // Node unit-test mode

  // ---------------------------------------------------------------------------
  //  DOM application
  // ---------------------------------------------------------------------------
  var els = {};
  var state = {
    data: null,
    assets: [],
    byId: {},
    results: [],
    selectedId: null,
    busy: false,
    limit: PAGE_SIZE,
    source: '',
    meta: {},
    error: '',
    summaries: {}
  };

  function $(id) { return document.getElementById(id); }

  function esc(v) {
    return String(v === null || v === undefined ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function fmtInt(n) {
    var s = String(toInt(n));
    var out = '';
    while (s.length > 3) { out = ',' + s.slice(-3) + out; s = s.slice(0, -3); }
    return s + out;
  }
  function fmtBytes(n) {
    n = Number(n) || 0;
    if (n >= 1048576) { return (n / 1048576).toFixed(1) + ' MiB'; }
    if (n >= 1024) { return Math.round(n / 1024) + ' KiB'; }
    return n + ' B';
  }
  function fmtTime(iso) {
    if (!iso) { return ''; }
    var d = new Date(iso);
    if (isNaN(d.getTime())) { return iso; }
    function p(x) { return (x < 10 ? '0' : '') + x; }
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
  }

  function callRuby(name, arg) {
    try {
      if (global.sketchup && typeof global.sketchup[name] === 'function') {
        if (arg === undefined) { global.sketchup[name](); } else { global.sketchup[name](arg); }
        return true;
      }
    } catch (e) {
      addLog('Ruby 호출 실패 (' + name + '): ' + e.message);
    }
    return false;
  }

  function summaryFor(asset) {
    var id = str(asset.id, '');
    if (!state.summaries[id]) { state.summaries[id] = summaryOf(asset); }
    return state.summaries[id];
  }

  // ---------------------------------------------------------------------------
  //  Rendering
  // ---------------------------------------------------------------------------
  function setStatus() {
    var n = state.assets.length;
    var sourceText = '';
    if (state.source === 'network') { sourceText = '실시간 API'; }
    else if (state.source === 'cache') { sourceText = '오프라인 캐시'; }
    else if (state.source === 'none' && !state.data) { sourceText = '카탈로그 없음'; }
    if (state.source === 'cache' && state.error) {
      sourceText += ' (네트워크 실패: ' + state.error + ')';
    }
    els.statusText.textContent = n
      ? (n + '종 · ' + sourceText + (state.error && state.source === 'cache' ? '' : ''))
      : (state.error ? ('카탈로그를 불러오지 못했습니다: ' + state.error) : '카탈로그 불러오는 중…');
    var meta = state.meta || {};
    var parts = [];
    if (meta.fetched_at) { parts.push('갱신 ' + fmtTime(meta.fetched_at)); }
    if (state.results.length !== n) { parts.push('검색 결과 ' + state.results.length + '종'); }
    els.statusMeta.textContent = parts.join(' · ');
  }

  function renderCategorySelect() {
    var cats = categoriesOf(state.assets);
    var html = '<option value="">전체 카테고리 (' + state.assets.length + ')</option>';
    cats.forEach(function (c) {
      html += '<option value="' + esc(c.id) + '">' + esc(c.ko) + ' (' + c.count + ')</option>';
    });
    var prev = els.category.value;
    els.category.innerHTML = html;
    if (prev) { els.category.value = prev; }
  }

  function cardHtml(asset) {
    var s = summaryFor(asset);
    var badges = '';
    if (s.has_release) { badges += '<span class="badge green">OBJ·STL</span>'; }
    else { badges += '<span class="badge amber">GLB</span>'; }
    if (s.triangles) { badges += '<span class="badge">' + fmtInt(s.triangles) + ' tris</span>'; }
    return '<div class="card' + (state.selectedId === s.id ? ' selected' : '') + '" data-id="' + esc(s.id) + '" title="' + esc(s.title_ko + ' / ' + s.title_en) + '">' +
      '<div class="card-thumb">' +
        '<div class="noimg">◫</div>' +
        '<img loading="lazy" src="' + esc(s.thumb_url) + '" alt="' + esc(s.title_ko) + '" onerror="this.style.display=\'none\'" />' +
      '</div>' +
      '<div class="card-body">' +
        '<div class="card-title">' + esc(s.title_ko || s.title_en) + '</div>' +
        '<div class="card-sub"><span>' + esc(s.category_ko) + '</span><span>' + esc(s.dimensions_text) + '</span></div>' +
        '<div class="card-badges">' + badges + '</div>' +
      '</div>' +
    '</div>';
  }

  function renderGrid() {
    var list = state.results;
    els.empty.classList.toggle('hidden', list.length > 0);
    if (!list.length) { els.grid.innerHTML = ''; return; }
    var slice = list.slice(0, state.limit);
    var html = slice.map(cardHtml).join('');
    if (list.length > slice.length) {
      html += '<div style="grid-column:1/-1;text-align:center;padding:6px 0">' +
        '<button class="btn ghost" id="more-btn">더 보기 (+' + Math.min(PAGE_SIZE, list.length - slice.length) + ' · 남은 ' + (list.length - slice.length) + ')</button></div>';
    }
    els.grid.innerHTML = html;
    var more = $('more-btn');
    if (more) {
      more.addEventListener('click', function () {
        state.limit += PAGE_SIZE;
        renderGrid();
      });
    }
  }

  function runSearch(resetLimit) {
    var q = els.search.value || '';
    var cat = els.category.value || '';
    var sort = els.sort.value || 'relevance';
    var results = searchAssets(state.assets, q, cat, sort);
    if (els.importable.checked) {
      results = results.filter(function (a) { return summaryFor(a).importable; });
    }
    state.results = results;
    if (resetLimit !== false) { state.limit = PAGE_SIZE; }
    renderGrid();
    setStatus();
  }

  function renderDetail() {
    var asset = state.selectedId ? state.byId[state.selectedId] : null;
    if (!asset) {
      els.detailEmpty.classList.remove('hidden');
      els.detailBody.classList.add('hidden');
      return;
    }
    var s = summaryFor(asset);
    els.detailEmpty.classList.add('hidden');
    els.detailBody.classList.remove('hidden');
    els.dThumb.src = s.thumb_url;
    els.dThumb.alt = s.title_ko;
    els.dThumb.onerror = function () { els.dThumb.style.visibility = 'hidden'; };
    els.dThumb.onload = function () { els.dThumb.style.visibility = 'visible'; };

    var badges = '';
    if (s.has_release) { badges += '<span class="badge green">Releases 원본 7종</span>'; }
    else { badges += '<span class="badge amber">웹 GLB</span>'; }
    if (s.quality) { badges += '<span class="badge blue">품질 ' + s.quality + '</span>'; }
    els.dBadges.innerHTML = badges;

    els.dTitleKo.textContent = s.title_ko || s.title_en;
    els.dTitleEn.textContent = s.title_en;

    var tex = s.texture_resolution || '-';
    if (s.texture_sets_count) { tex += ' · ' + s.texture_sets_count + '세트'; }
    var rows = [
      ['분류', (s.category_ko || '-') + (s.category_en ? ' · ' + s.category_en : '')],
      ['삼각형', fmtInt(s.triangles) + ' tris' + (s.meshes ? ' · ' + fmtInt(s.meshes) + ' 메시' : '') + (s.materials ? ' · ' + s.materials + ' 재질' : '')],
      ['크기 (가로×깊이×높이)', s.dimensions_text],
      ['텍스처', tex],
      ['포맷', s.formats.join(' · ') || '-'],
      ['에셋 ID', '<code>' + esc(s.id) + '</code>'],
      ['갱신', esc(fmtTime(s.updated_at) || '-')]
    ];
    els.dMeta.innerHTML = rows.map(function (r) {
      return '<dt>' + esc(r[0]) + '</dt><dd>' + r[1] + '</dd>';
    }).join('');

    var desc = s.description_ko || s.description_en || '설명이 없습니다.';
    els.dDesc.textContent = desc;

    els.dLicense.innerHTML =
      '<div><strong>' + esc(s.license_id) + '</strong> — 상업 이용·개작·재배포 가능, <b>출처 표시 필수</b></div>' +
      '<div style="margin-top:4px">제작: ' + esc(s.author) + '</div>' +
      '<div style="margin-top:4px">' + esc(s.attribution) + '</div>' +
      '<div style="margin-top:4px"><a href="#" id="license-link">' + esc(s.license_url) + '</a> · <a href="#" id="source-link">에셋 페이지</a></div>';

    var plans = s.import_plans;
    var note = '';
    if (plans.length) {
      note = '임포트 순서: ' + plans.map(function (p) { return p.label; }).join(' → ') +
        '. 실패하면 다음 방법으로 자동 전환됩니다. 다운로드 파일은 크기·SHA-256으로 검증합니다.';
      if (plans.length === 1 && plans[0].kind === 'glb') {
        note += ' GLB 직접 임포트는 SketchUp 2024.0 이상 Pro/Studio에서 동작합니다.';
      }
    } else {
      note = '이 에셋은 임포트할 수 있는 파일이 없습니다.';
    }
    els.dPlanNote.textContent = note;

    els.importBtn.disabled = state.busy || !plans.length;
    els.importBtn.textContent = state.busy ? '⏳ 임포트 진행 중…' : '⬇ 원클릭 임포트';

    var licLink = $('license-link');
    if (licLink) {
      licLink.addEventListener('click', function (ev) { ev.preventDefault(); callRuby('df_open_url', s.license_url); });
    }
    var srcLink = $('source-link');
    if (srcLink) {
      srcLink.addEventListener('click', function (ev) { ev.preventDefault(); callRuby('df_open_url', s.page_url); });
    }
  }

  function selectAsset(id) {
    state.selectedId = id;
    var cards = els.grid.querySelectorAll('.card');
    for (var i = 0; i < cards.length; i++) {
      cards[i].classList.toggle('selected', cards[i].getAttribute('data-id') === id);
    }
    renderDetail();
  }

  // ---------------------------------------------------------------------------
  //  Progress / result
  // ---------------------------------------------------------------------------
  function setBar(pct) {
    els.progressBar.style.width = Math.max(0, Math.min(100, pct)) + '%';
  }
  function addLog(line) {
    var cur = els.progressLog.textContent;
    var lines = (cur ? cur.split('\n') : []);
    lines.push(line);
    while (lines.length > 40) { lines.shift(); }
    els.progressLog.textContent = lines.join('\n');
    els.progressLog.scrollTop = els.progressLog.scrollHeight;
  }

  function onProgress(p) {
    if (!p) { return; }
    els.progressBox.classList.remove('hidden');
    var phase = p.phase;
    if (phase === 'check') {
      els.progressLabel.textContent = '캐시 확인 중…';
    } else if (phase === 'download') {
      els.progressLabel.textContent = '다운로드 중: ' + p.file;
      setBar(15);
      addLog('↓ ' + p.file + (p.bytes ? ' (' + fmtBytes(p.bytes) + ')' : ''));
    } else if (phase === 'cached') {
      els.progressLabel.textContent = '캐시 재사용 (검증됨): ' + p.file;
      setBar(45);
      addLog('♻ 캐시 ' + p.file + ' · ' + fmtBytes(p.bytes) + ' · sha256 ' + str(p.sha256, '').slice(0, 12) + '…');
    } else if (phase === 'verified') {
      els.progressLabel.textContent = '검증 완료: ' + p.file;
      setBar(55);
      addLog('✓ ' + p.file + ' · ' + fmtBytes(p.bytes) + ' · sha256 ' + str(p.sha256, '').slice(0, 12) + '…');
    } else if (phase === 'extract') {
      els.progressLabel.textContent = '압축 해제 완료 (' + p.target + ')';
      setBar(65);
      addLog('📦 ' + p.target + ' 압축 해제 · ' + p.count + '개 파일');
    } else if (phase === 'import') {
      els.progressLabel.textContent = 'SketchUp 임포트 중: ' + p.file + ' (' + p.format + ')';
      setBar(80);
      addLog('⤵ model.import(' + p.format + ') · ' + p.file);
    } else if (phase === 'fallback') {
      els.progressLabel.textContent = '다음 방법 시도: ' + p.to;
      setBar(20);
      addLog('⚠ ' + p.from + ' 실패: ' + p.reason);
    } else if (phase === 'warning') {
      addLog('⚠ ' + p.message);
    } else if (phase === 'done') {
      els.progressLabel.textContent = '완료';
      setBar(100);
    } else if (phase === 'error') {
      els.progressLabel.textContent = '실패';
      setBar(100);
    } else if (phase === 'cancel' || phase === 'idle') {
      els.progressLabel.textContent = p.message || phase;
    }
  }

  function setBusy(busy) {
    state.busy = busy;
    els.importBtn.disabled = busy || !state.selectedId;
    els.cancelBtn.disabled = !busy;
    els.importBtn.textContent = busy ? '⏳ 임포트 진행 중…' : '⬇ 원클릭 임포트';
  }

  function onImportResult(res) {
    res = res || {};
    setBusy(false);
    els.resultBox.classList.remove('hidden');
    if (res.ok) {
      els.resultBox.className = 'result-box ok';
      var lines = [];
      lines.push('<strong>✅ SketchUp 임포트 완료</strong>');
      lines.push('<div class="row">방식: ' + esc(res.plan_label || res.format || '') + '</div>');
      lines.push('<div class="row">파일: <code>' + esc(res.file || '') + '</code> · ' + esc(fmtBytes(res.bytes || 0)) + '</div>');
      if (res.sha256) { lines.push('<div class="row">SHA-256: <code>' + esc(res.sha256) + '</code></div>'); }
      if (res.entity_name) { lines.push('<div class="row">그룹: ' + esc(res.entity_name) + '</div>'); }
      if (res.size_m) { lines.push('<div class="row">크기: ' + esc(res.size_m.join(' × ')) + ' m · 바닥 z=0 · XY 원점 정렬</div>'); }
      lines.push('<div class="row">속성: <code>3DFreeland</code> 사전에 df_asset_id · df_license · df_attribution 기록됨</div>');
      if (res.warnings && res.warnings.length) {
        lines.push('<div class="row" style="color:#f3cf7a">주의: ' + esc(res.warnings.join(' / ')) + '</div>');
      }
      if (res.tried && res.tried.length) {
        lines.push('<div class="row" style="color:#93a0b8">건너뛴 방법: ' + esc(res.tried.map(function (t) { return t.label + ' (' + t.error + ')'; }).join(' / ')) + '</div>');
      }
      els.resultBox.innerHTML = lines.join('');
    } else {
      els.resultBox.className = 'result-box err';
      var out = ['<strong>❌ 임포트 실패</strong>'];
      out.push('<div class="row">' + esc(res.error || '알 수 없는 오류') + '</div>');
      if (res.hint) { out.push('<div class="row" style="margin-top:5px;color:#f3cf7a">' + esc(res.hint) + '</div>'); }
      if (res.page_url) {
        out.push('<div style="margin-top:7px"><button class="btn ghost small" id="result-page-btn">에셋 페이지 열기</button></div>');
      }
      els.resultBox.innerHTML = out.join('');
      var btn = $('result-page-btn');
      if (btn) {
        btn.addEventListener('click', function () { callRuby('df_open_url', res.page_url); });
      }
    }
  }

  function copyText(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }

  // ---------------------------------------------------------------------------
  //  Catalog bridge (called from Ruby via dialog.execute_script)
  // ---------------------------------------------------------------------------
  function onCatalogLoading() {
    els.statusText.textContent = '카탈로그 새로고침 중…';
  }

  function onCatalog(text, meta, source, error) {
    state.meta = meta || {};
    state.source = source || '';
    state.error = error || '';
    var data = null;
    if (text) {
      try { data = JSON.parse(text); } catch (e) { data = null; }
    }
    if (!data || !Array.isArray(data.assets)) {
      if (source !== 'none') {
        els.statusText.textContent = '카탈로그를 읽을 수 없습니다' + (error ? ': ' + error : '');
      } else if (error) {
        els.statusText.textContent = '카탈로그를 불러오지 못했습니다: ' + error;
      }
      return;
    }
    state.data = data;
    state.assets = data.assets;
    state.byId = {};
    state.summaries = {};
    data.assets.forEach(function (a) {
      if (a && a.id) { state.byId[a.id] = a; }
    });
    renderCategorySelect();
    runSearch(true);
    if (state.selectedId && state.byId[state.selectedId]) {
      renderDetail();
    } else {
      state.selectedId = null;
      renderDetail();
    }
  }

  // ---------------------------------------------------------------------------
  //  Wiring
  // ---------------------------------------------------------------------------
  function bindEvents() {
    var timer = null;
    els.search.addEventListener('input', function () {
      if (timer) { clearTimeout(timer); }
      timer = setTimeout(function () { runSearch(true); }, 110);
    });
    els.category.addEventListener('change', function () { runSearch(true); });
    els.sort.addEventListener('change', function () { runSearch(true); });
    els.importable.addEventListener('change', function () { runSearch(true); });

    els.grid.addEventListener('click', function (ev) {
      var node = ev.target;
      while (node && node !== els.grid && !(node.classList && node.classList.contains('card'))) {
        node = node.parentNode;
      }
      if (node && node !== els.grid && node.getAttribute) {
        selectAsset(node.getAttribute('data-id'));
      }
    });

    els.refresh.addEventListener('click', function () {
      onCatalogLoading();
      callRuby('df_refresh');
    });
    els.openCache.addEventListener('click', function () {
      callRuby('df_open_folder', state.selectedId || '');
    });
    els.importBtn.addEventListener('click', startImport);
    els.cancelBtn.addEventListener('click', function () { callRuby('df_cancel'); });
    els.pageBtn.addEventListener('click', function () {
      var asset = state.selectedId ? state.byId[state.selectedId] : null;
      if (asset) { callRuby('df_open_url', summaryFor(asset).page_url); }
    });
    els.copyAttrBtn.addEventListener('click', function () {
      var asset = state.selectedId ? state.byId[state.selectedId] : null;
      if (!asset) { return; }
      var text = summaryFor(asset).attribution;
      var ok = copyText(text);
      els.copyAttrBtn.textContent = ok ? '✓ 복사됨' : '복사 실패';
      setTimeout(function () { els.copyAttrBtn.textContent = '출처 문구 복사'; }, 1500);
    });
  }

  function startImport() {
    if (state.busy || !state.selectedId) { return; }
    var asset = state.byId[state.selectedId];
    if (!asset) { return; }
    setBusy(true);
    els.resultBox.classList.add('hidden');
    els.progressBox.classList.remove('hidden');
    els.progressLog.textContent = '';
    els.progressLabel.textContent = '임포트 준비 중…';
    setBar(5);
    var sent = callRuby('df_import', JSON.stringify(asset));
    if (!sent) {
      setBusy(false);
      onImportResult({ ok: false, error: 'SketchUp 브리지(sketchup.df_import)를 찾을 수 없습니다. 확장 프로그램을 Extension Manager에서 다시 활성화해 주세요.' });
    }
  }

  function init() {
    els = {
      search: $('search'), category: $('category'), sort: $('sort'), importable: $('importable'),
      refresh: $('refresh'), openCache: $('open-cache'),
      statusText: $('status-text'), statusMeta: $('status-meta'),
      grid: $('grid'), empty: $('empty'),
      detailEmpty: $('detail-empty'), detailBody: $('detail-body'),
      dThumb: $('d-thumb'), dBadges: $('d-badges'), dTitleKo: $('d-title-ko'), dTitleEn: $('d-title-en'),
      dMeta: $('d-meta'), dDesc: $('d-desc'), dLicense: $('d-license'), dPlanNote: $('d-plan-note'),
      importBtn: $('import-btn'), pageBtn: $('page-btn'), copyAttrBtn: $('copy-attr-btn'),
      progressBox: $('progress-box'), progressLabel: $('progress-label'), progressBar: $('progress-bar'),
      progressLog: $('progress-log'), cancelBtn: $('cancel-btn'), resultBox: $('result-box')
    };
    bindEvents();
    global.DFreelandBridge = {
      onCatalog: onCatalog,
      onCatalogLoading: onCatalogLoading,
      onProgress: onProgress,
      onImportResult: onImportResult,
      onCacheInfo: function (info) {
        addLog('캐시 폴더: ' + str(hashOf(info).cache_dir, ''));
      }
    };
    var ok = callRuby('df_ready');
    if (!ok) {
      els.statusText.textContent = 'SketchUp 브리지를 기다리는 중… (확장 프로그램이 활성화되어 있는지 확인하세요)';
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})(typeof window !== 'undefined' ? window : this);
