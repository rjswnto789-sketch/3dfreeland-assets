/* 3DFreeland Free 3D Assets — VS Code webview UI
 * Pure catalog/search helpers are exported for Node unit tests (module.exports).
 * Talks to extension.js through postMessage / onmessage (VS Code webview API).
 */
(function (global) {
  'use strict';

  var THUMB_BASE = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/catalog/thumbs-jpg/';
  var PAGE_SIZE = 48;
  var FRAMEWORKS = [
    { id: 'three', label: 'Three.js (ES modules)', formats: ['GLB', 'OBJ', 'STL'] },
    { id: 'r3f', label: 'React Three Fiber', formats: ['GLB', 'OBJ', 'STL'] },
    { id: 'babylon', label: 'Babylon.js', formats: ['GLB', 'OBJ', 'STL'] },
    { id: 'aframe', label: 'A-Frame', formats: ['GLB', 'OBJ'] },
    { id: 'model-viewer', label: 'HTML <model-viewer>', formats: ['GLB'] }
  ];

  // ---------------------------------------------------------------------------
  //  Pure helpers (mirrored in lib/catalog.js and the SketchUp extension)
  // ---------------------------------------------------------------------------
  function hashOf(v) { return v && typeof v === 'object' && !Array.isArray(v) ? v : {}; }
  function arr(v) { return Array.isArray(v) ? v : []; }
  function str(v, d) {
    if (typeof v === 'string') { return v; }
    if (v === null || v === undefined) { return d === undefined ? '' : d; }
    return String(v);
  }
  function toInt(v) { var n = Number(v); return isFinite(n) ? Math.round(n) : 0; }
  function toFloat(v) { var n = Number(v); return isFinite(n) ? n : 0; }
  function safeId(v) { var out = str(v, '').replace(/[^A-Za-z0-9._-]/g, '_'); return out || 'asset'; }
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
  function hasWebGlb(asset) { return str(hashOf(hashOf(asset).download).web_glb_url, '').trim() !== ''; }

  function downloadOptionsOf(asset) {
    var options = [];
    var obj = findFile(asset, 'OBJ');
    var stl = findFile(asset, 'STL');
    var glbRel = findFile(asset, 'GLB');
    if (obj) {
      var fmts = ['OBJ'];
      if (findFile(asset, 'MTL')) { fmts.push('MTL'); }
      if (findFile(asset, 'TEXTURE_2K')) { fmts.push('TEXTURE_2K'); }
      options.push({ id: 'OBJ', label: 'OBJ + MTL + 2K 텍스처', formats: fmts, snippet: true, preview: false });
    }
    if (stl) { options.push({ id: 'STL', label: 'STL (지오메트리만)', formats: ['STL'], snippet: true, preview: false }); }
    if (glbRel) {
      options.push({ id: 'GLB', label: 'GLB (원본 · 2K PBR 내장)', formats: ['GLB'], snippet: true, preview: true });
    } else if (hasWebGlb(asset)) {
      options.push({ id: 'GLB', label: 'GLB (웹 배포본)', formats: ['GLB'], snippet: true, preview: true });
    }
    [['GLTF', 'glTF 2.0 (ZIP)'], ['BLEND', 'Blender (.blend)'], ['FBX', 'FBX'], ['TEXTURE_2K', '2K 텍스처 ZIP'], ['COMPLETE', '통합 ZIP (전체 포맷)']].forEach(function (pair) {
      if (findFile(asset, pair[0])) {
        options.push({ id: pair[0], label: pair[1], formats: [pair[0]], snippet: false, preview: false });
      }
    });
    return options;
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
    var t = hashOf(asset.titles), lic = hashOf(asset.license);
    var author = str(asset.author, '최건주 (3DFreeland)');
    var licId = str(lic.id, 'CC BY 4.0');
    var licUrl = str(lic.url, 'https://creativecommons.org/licenses/by/4.0/');
    return '"' + str(t.ko, str(asset.id, '')) + '" (' + str(t.en, '') + ') by ' + author + ' / 3DFreeland — ' +
      'License: ' + licId + ' (' + licUrl + '). Source: ' + pageUrlOf(asset);
  }
  function summaryOf(asset) {
    var a = hashOf(asset);
    var t = hashOf(a.titles), cat = hashOf(a.category), sp = hashOf(a.specs);
    var lic = hashOf(a.license), dm = hashOf(sp.dimensions_m), desc = hashOf(a.descriptions);
    var id = str(a.id, '');
    var x = toFloat(dm.x), y = toFloat(dm.y), z = toFloat(dm.z);
    var dims = (x > 0 && y > 0 && z > 0) ? (x.toFixed(2) + ' × ' + y.toFixed(2) + ' × ' + z.toFixed(2) + ' m') : '-';
    var opts = downloadOptionsOf(a);
    return {
      id: id,
      title_ko: str(t.ko, ''), title_en: str(t.en, ''),
      category_id: str(cat.id, ''), category_ko: str(cat.ko, ''), category_en: str(cat.en, ''),
      triangles: toInt(sp.triangles), meshes: toInt(sp.meshes), materials: toInt(sp.materials),
      dimensions_m: { x: x, y: y, z: z }, dimensions_text: dims,
      texture_resolution: str(sp.texture_resolution, '-'), texture_sets_count: toInt(sp.texture_sets_count),
      formats: formatList(a),
      license_id: str(lic.id, 'CC BY 4.0'), license_url: str(lic.url, 'https://creativecommons.org/licenses/by/4.0/'),
      attribution: attributionOf(a), author: str(a.author, '최건주 (3DFreeland)'),
      page_url: pageUrlOf(a), thumb_url: thumbUrl(id),
      description_ko: str(desc.ko, ''), description_en: str(desc.en, ''),
      quality: toInt(hashOf(a.quality).score), updated_at: str(a.updated_at, ''),
      has_release: githubFiles(a).length > 0,
      download_options: opts
    };
  }
  function categoriesOf(assets) {
    var counts = {}, derived = {}, order = [];
    arr(assets).forEach(function (a) {
      var cat = hashOf(hashOf(a).category);
      var cid = str(cat.id, '');
      if (!cid) { return; }
      if (!counts[cid]) { counts[cid] = 0; order.push(cid); }
      counts[cid] += 1;
      if (!derived[cid]) { derived[cid] = { id: cid, ko: str(cat.ko, cid), en: str(cat.en, cid), count: 0 }; }
    });
    order.sort(function (a, b) { return counts[b] - counts[a] || (a < b ? -1 : 1); });
    return order.map(function (cid) { var e = derived[cid]; e.count = counts[cid]; return e; });
  }
  function searchAssets(assets, query, categoryId, sortMode) {
    var q = str(query, '').trim().toLowerCase();
    var tokens = q ? q.split(/\s+/).map(function (t) { return t.replace(/^,+/, '').replace(/,+$/, ''); }).filter(function (t) { return t.length > 0; }) : [];
    var filter = str(categoryId, '').trim().toLowerCase();
    if (filter === 'all' || filter === '전체' || filter === '*') { filter = ''; }
    var ranked = [];
    arr(assets).forEach(function (a) {
      if (!a || typeof a !== 'object') { return; }
      var cat = hashOf(a.category);
      if (filter) {
        var matched = ['id', 'ko', 'en'].some(function (k) { return str(cat[k], '').toLowerCase() === filter; });
        if (!matched) { return; }
      }
      var sp = hashOf(a.specs), t = hashOf(a.titles), d = hashOf(a.descriptions);
      var ko = str(t.ko, ''), en = str(t.en, '');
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
        score: score, tri: toInt(sp.triangles), quality: toInt(hashOf(a.quality).score),
        name: ko || en, updated: str(a.updated_at, ''), id: str(a.id, ''), asset: a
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
        var c;
        if (typeof a === 'number' && typeof b === 'number') { c = a === b ? 0 : (a < b ? -1 : 1); }
        else { var as = String(a), bs = String(b); c = as === bs ? 0 : (as < bs ? -1 : 1); }
        if (c !== 0) { return dir === 1 ? c : -c; }
      }
      return x.id < y.id ? -1 : (x.id > y.id ? 1 : 0);
    });
    return ranked.map(function (r) { return r.asset; });
  }
  function frameworksForFormat(format) {
    var fmt = str(format, 'GLB').toUpperCase();
    return FRAMEWORKS.filter(function (f) { return f.formats.indexOf(fmt) >= 0; });
  }

  var pure = {
    searchAssets: searchAssets, categoriesOf: categoriesOf, summaryOf: summaryOf,
    downloadOptionsOf: downloadOptionsOf, attributionOf: attributionOf, thumbUrl: thumbUrl,
    formatList: formatList, frameworksForFormat: frameworksForFormat, FRAMEWORKS: FRAMEWORKS
  };
  if (typeof module !== 'undefined' && module.exports) { module.exports = pure; }
  if (typeof document === 'undefined') { return; }

  // ---------------------------------------------------------------------------
  //  Webview DOM app
  // ---------------------------------------------------------------------------
  var api = (typeof acquireVsCodeApi === 'function') ? acquireVsCodeApi() : {
    postMessage: function (m) { (global.__posted = global.__posted || []).push(m); },
    setState: function () {}, getState: function () { return null; }
  };
  function post(message) { try { api.postMessage(message); } catch (e) { /* ignore */ } }

  var els = {};
  var state = {
    data: null, assets: [], byId: {}, results: [], selectedId: null, limit: PAGE_SIZE,
    source: '', meta: {}, error: '', summaries: {}, summarySource: {},
    busyDownload: false, busyPreview: false, previewOpen: false, previewId: null, pendingSelect: null
  };

  function $(id) { return document.getElementById(id); }
  function esc(v) {
    return String(v === null || v === undefined ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function fmtInt(n) {
    var s = String(toInt(n)), out = '';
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
  function summaryFor(asset) {
    var id = str(asset.id, '');
    if (!state.summaries[id]) { state.summaries[id] = summaryOf(asset); }
    return state.summaries[id];
  }

  function setStatus() {
    var n = state.assets.length;
    var src = '';
    if (state.source === 'network') { src = '실시간 API'; }
    else if (state.source === 'cache') { src = '오프라인 캐시' + (state.error ? ' (네트워크 실패: ' + state.error + ')' : ''); }
    else if (state.source === 'none') { src = '카탈로그 없음'; }
    var text;
    if (n) { text = n + '종 · ' + src; }
    else if (state.error) { text = '카탈로그를 불러오지 못했습니다: ' + state.error; }
    else { text = '카탈로그 불러오는 중…'; }
    els.statusText.textContent = text;
    var parts = [];
    if (state.meta && state.meta.fetched_at) { parts.push('갱신 ' + fmtTime(state.meta.fetched_at)); if (state.source === 'cache') { parts.push('오래된 캐시 — ↻ 새로고침 권장'); } }
    if (state.results.length !== n && n) { parts.push('검색 결과 ' + state.results.length + '종'); }
    els.statusMeta.textContent = parts.join(' · ');
  }

  function renderCategorySelect() {
    var cats = categoriesOf(state.assets);
    var html = '<option value="">전체 카테고리 (' + state.assets.length + ')</option>';
    cats.forEach(function (c) { html += '<option value="' + esc(c.id) + '">' + esc(c.ko) + ' (' + c.count + ')</option>'; });
    var prev = els.category.value;
    els.category.innerHTML = html;
    if (prev) { els.category.value = prev; }
  }

  function cardHtml(asset) {
    var s = summaryFor(asset);
    var badges = s.has_release ? '<span class="badge green">OBJ·STL·GLB</span>' : '<span class="badge amber">GLB</span>';
    if (s.triangles) { badges += '<span class="badge">' + fmtInt(s.triangles) + ' tris</span>'; }
    return '<div class="card' + (state.selectedId === s.id ? ' selected' : '') + '" data-id="' + esc(s.id) + '" title="' + esc(s.title_ko + ' / ' + s.title_en) + '">' +
      '<div class="card-thumb"><div class="noimg">◫</div>' +
      '<img loading="lazy" src="' + esc(s.thumb_url) + '" alt="' + esc(s.title_ko) + '" /></div>' +
      '<div class="card-body"><div class="card-title">' + esc(s.title_ko || s.title_en) + '</div>' +
      '<div class="card-sub"><span>' + esc(s.category_ko) + '</span><span>' + esc(s.dimensions_text) + '</span></div>' +
      '<div class="card-badges">' + badges + '</div></div></div>';
  }

  function renderGrid() {
    var list = state.results;
    els.empty.classList.toggle('hidden', list.length > 0);
    if (!list.length) { els.grid.innerHTML = ''; return; }
    var slice = list.slice(0, state.limit);
    var html = slice.map(cardHtml).join('');
    if (list.length > slice.length) {
      html += '<div style="grid-column:1/-1;text-align:center;padding:6px 0"><button class="btn ghost" id="more-btn">더 보기 (+' + Math.min(PAGE_SIZE, list.length - slice.length) + ' · 남은 ' + (list.length - slice.length) + ')</button></div>';
    }
    els.grid.innerHTML = html;
    var imgs = els.grid.querySelectorAll('.card-thumb img');
    for (var i = 0; i < imgs.length; i++) {
      imgs[i].addEventListener('error', function () { this.style.display = 'none'; });
    }
    var more = $('more-btn');
    if (more) { more.addEventListener('click', function () { state.limit += PAGE_SIZE; renderGrid(); }); }
  }

  function runSearch(resetLimit) {
    var results = searchAssets(state.assets, els.search.value || '', els.category.value || '', els.sort.value || 'relevance');
    state.results = results;
    if (resetLimit !== false) { state.limit = PAGE_SIZE; }
    renderGrid();
    setStatus();
  }

  function renderFrameworkSelect(format) {
    var fws = frameworksForFormat(format);
    var html = '';
    fws.forEach(function (f) { html += '<option value="' + esc(f.id) + '">' + esc(f.label) + '</option>'; });
    var prev = els.framework.value;
    els.framework.innerHTML = html;
    if (prev && fws.some(function (f) { return f.id === prev; })) { els.framework.value = prev; }
    var option = currentOption();
    var canSnippet = !!(option && option.snippet && fws.length);
    els.snippetBtn.disabled = !canSnippet;
    els.snippetBtn.textContent = canSnippet
      ? '⌨ 코드 스니펫 삽입 (CC BY 4.0 출처 주석 포함)'
      : '⌨ 코드 스니펫 — 이 포맷은 GLB/OBJ/STL에서 사용하세요';
  }

  function currentOption() {
    var asset = state.selectedId ? state.byId[state.selectedId] : null;
    if (!asset) { return null; }
    var s = summaryFor(asset);
    var fmt = els.format.value;
    for (var i = 0; i < s.download_options.length; i++) {
      if (s.download_options[i].id === fmt) { return s.download_options[i]; }
    }
    return null;
  }

  function renderFormatSelect(summary) {
    var html = '';
    summary.download_options.forEach(function (o) {
      html += '<option value="' + esc(o.id) + '">' + esc(o.label) + '</option>';
    });
    els.format.innerHTML = html;
    // default to GLB if available (3D preview + snippets work with it)
    if (summary.download_options.some(function (o) { return o.id === 'GLB'; })) { els.format.value = 'GLB'; }
    renderFrameworkSelect(els.format.value);
  }

  function closePreview() {
    state.previewOpen = false;
    state.previewId = null;
    els.previewHost.classList.add('hidden');
    els.previewHost.innerHTML = '';
    els.previewClose.classList.add('hidden');
    els.previewStatus.classList.add('hidden');
    els.dThumb.classList.remove('hidden');
    if (global.DFPreview && typeof global.DFPreview.dispose === 'function') {
      try { global.DFPreview.dispose(); } catch (e) { /* ignore */ }
    }
    els.previewBtn.textContent = '🧊 3D 미리보기';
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
    if (state.previewId && state.previewId !== s.id) { closePreview(); }

    var badges = s.has_release ? '<span class="badge green">Releases 원본 7종</span>' : '<span class="badge amber">웹 GLB</span>';
    if (s.quality) { badges += '<span class="badge blue">품질 ' + s.quality + '</span>'; }
    els.dBadges.innerHTML = badges;
    els.dTitleKo.textContent = s.title_ko || s.title_en;
    els.dTitleEn.textContent = s.title_en;

    renderFormatSelect(s);

    var tex = s.texture_resolution || '-';
    if (s.texture_sets_count) { tex += ' · ' + s.texture_sets_count + '세트'; }
    var rows = [
      ['분류', esc(s.category_ko || '-') + (s.category_en ? ' · ' + esc(s.category_en) : '')],
      ['삼각형', fmtInt(s.triangles) + ' tris' + (s.meshes ? ' · ' + fmtInt(s.meshes) + ' 메시' : '') + (s.materials ? ' · ' + s.materials + ' 재질' : '')],
      ['크기 (가로×깊이×높이)', esc(s.dimensions_text)],
      ['텍스처', esc(tex)],
      ['포맷', esc(s.formats.join(' · ') || '-')],
      ['에셋 ID', '<code>' + esc(s.id) + '</code>'],
      ['갱신', esc(fmtTime(s.updated_at) || '-')]
    ];
    els.dMeta.innerHTML = rows.map(function (r) { return '<dt>' + esc(r[0]) + '</dt><dd>' + r[1] + '</dd>'; }).join('');
    els.dDesc.textContent = s.description_ko || s.description_en || '설명이 없습니다.';
    els.dLicense.innerHTML =
      '<div><strong>' + esc(s.license_id) + '</strong> — 상업 이용·개작·재배포 가능, <b>출처 표시 필수</b></div>' +
      '<div style="margin-top:4px">제작: ' + esc(s.author) + '</div>' +
      '<div style="margin-top:4px">' + esc(s.attribution) + '</div>';

    var releaseText = s.has_release
      ? 'Releases 원본(OBJ·MTL·2K 텍스처·STL·GLB 등 7종). 모든 파일은 크기·SHA-256으로 검증합니다.'
      : '웹 배포 GLB 전용 에셋입니다(웹 GLB 크기 + 첫 다운로드 SHA-256 기록 검증).';
    els.dPlanNote.textContent = releaseText + ' 공개 3D 미리보기와 코드 스니펫은 GLB로 동작합니다.';
    updateActionButtons();
  }

  function updateActionButtons() {
    var option = currentOption();
    els.downloadBtn.disabled = state.busyDownload || !option;
    els.downloadBtn.textContent = state.busyDownload ? '⏳ 다운로드 중…' : '⬇ 워크스페이스에 다운로드';
    els.previewBtn.disabled = state.busyPreview;
    els.previewBtn.textContent = state.previewOpen ? '✕ 미리보기 닫기' : (state.busyPreview ? '⏳ 미리보기 준비 중…' : '🧊 3D 미리보기');
  }

  function selectAsset(id) {
    if (!state.byId[id]) { return; }
    state.selectedId = id;
    var cards = els.grid.querySelectorAll('.card');
    for (var i = 0; i < cards.length; i++) { cards[i].classList.toggle('selected', cards[i].getAttribute('data-id') === id); }
    renderDetail();
    if (window.innerWidth < 660) {
      try { els.detail.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) { /* old engines */ }
    }
  }

  // ---------------------------------------------------------------------------
  //  Progress / result UI
  // ---------------------------------------------------------------------------
  function setBar(pct) { els.progressBar.style.width = Math.max(0, Math.min(100, pct)) + '%'; }
  function addLog(line) {
    var lines = els.progressLog.textContent ? els.progressLog.textContent.split('\n') : [];
    lines.push(line);
    while (lines.length > 40) { lines.shift(); }
    els.progressLog.textContent = lines.join('\n');
    els.progressLog.scrollTop = els.progressLog.scrollHeight;
  }
  function showProgressBox(label, pct) {
    els.progressBox.classList.remove('hidden');
    els.progressLabel.textContent = label;
    setBar(pct);
  }

  function showDownloadResult(res) {
    els.resultBox.classList.remove('hidden');
    els.resultBox.className = 'result-box ok';
    var lines = ['<strong>✅ 다운로드 완료 — ' + esc(res.format) + '</strong>'];
    lines.push('<div class="row">폴더: <code>' + esc(res.relativeDir) + '</code>' + (res.mainFile ? ' · 메인 파일: <code>' + esc(res.mainFile) + '</code>' : '') + '</div>');
    (res.files || []).forEach(function (f) {
      lines.push('<div class="row">· <code>' + esc(f.filename) + '</code> ' + fmtBytes(f.bytes) + (f.cached ? ' (캐시 검증 재사용)' : '') + (f.extracted ? ' · 압축 해제 ' + f.extracted.length + '개 파일' : '') + '</div>');
    });
    if (res.warnings && res.warnings.length) { lines.push('<div class="row warn">주의: ' + esc(res.warnings.join(' / ')) + '</div>'); }
    lines.push('<div class="row" style="margin-top:5px">이제 위의 <b>코드 스니펫</b>에서 프레임워크를 고르고 <b>코드 스니펫 삽입</b>을 누르면 현재 파일 기준 상대 경로로 코드가 들어갑니다.</div>');
    lines.push('<div style="margin-top:6px"><button class="btn ghost small" id="reveal-btn">📁 폴더 열기</button></div>');
    els.resultBox.innerHTML = lines.join('');
    var reveal = $('reveal-btn');
    if (reveal) { reveal.addEventListener('click', function () { post({ type: 'reveal', dir: res.dir }); }); }
  }
  function showErrorResult(title, error, extra) {
    els.resultBox.classList.remove('hidden');
    els.resultBox.className = 'result-box err';
    els.resultBox.innerHTML = '<strong>❌ ' + esc(title) + '</strong><div class="row">' + esc(error || '알 수 없는 오류') + '</div>' +
      (extra ? '<div class="row warn" style="margin-top:4px">' + esc(extra) + '</div>' : '');
  }

  // ---------------------------------------------------------------------------
  //  Host messages (extension.js → webview)
  // ---------------------------------------------------------------------------
  function onCatalog(m) {
    state.meta = m.meta || {};
    state.source = m.source || '';
    state.error = m.error || '';
    var data = null;
    if (m.text) { try { data = JSON.parse(m.text); } catch (e) { data = null; } }
    if (!data || !Array.isArray(data.assets)) {
      setStatus();
      if (state.error) { showErrorResult('카탈로그를 불러오지 못했습니다', state.error, '↻ 새로고침을 다시 시도해 주세요.'); }
      return;
    }
    state.data = data;
    state.assets = data.assets;
    state.byId = {};
    state.summaries = {};
    data.assets.forEach(function (a) { if (a && a.id) { state.byId[a.id] = a; } });
    renderCategorySelect();
    runSearch(true);
    if (state.pendingSelect && state.byId[state.pendingSelect]) {
      var id = state.pendingSelect;
      state.pendingSelect = null;
      els.search.value = ''; els.category.value = '';
      runSearch(true);
      selectAsset(id);
    } else if (state.selectedId && state.byId[state.selectedId]) {
      renderDetail();
    }
  }

  function handleHostMessage(m) {
    if (!m || typeof m !== 'object') { return; }
    switch (m.type) {
      case 'catalog':
        onCatalog(m);
        break;
      case 'select':
        if (state.byId[m.id]) {
          els.search.value = ''; els.category.value = '';
          runSearch(true);
          selectAsset(m.id);
          var card = els.grid.querySelector('.card[data-id="' + m.id + '"]');
          if (card && card.scrollIntoView) { try { card.scrollIntoView({ block: 'nearest' }); } catch (e) { /* ignore */ } }
        } else {
          state.pendingSelect = m.id;
        }
        break;
      case 'busy':
        if (m.action === 'preview') {
          state.busyPreview = true;
          els.previewStatus.classList.remove('hidden');
          els.previewStatus.textContent = m.message || '준비 중…';
          updateActionButtons();
        }
        break;
      case 'previewReady': {
        state.busyPreview = false;
        state.previewOpen = true;
        state.previewId = m.id;
        els.previewHost.classList.remove('hidden');
        els.previewHost.innerHTML = '';
        els.previewClose.classList.remove('hidden');
        els.dThumb.classList.add('hidden');
        els.previewStatus.classList.remove('hidden');
        els.previewStatus.textContent = '3D 미리보기 로딩 중… (' + fmtBytes(m.bytes) + (m.cached ? ' · 캐시' : '') + ')';
        updateActionButtons();
        if (!global.DFPreview || typeof global.DFPreview.load !== 'function') {
          els.previewStatus.textContent = '3D 미리보기 모듈(preview3d.js)을 불러오지 못했습니다.';
          break;
        }
        global.DFPreview.load(m.uri, els.previewHost).then(function (info) {
          if (state.previewId !== m.id) { return; }
          els.previewStatus.textContent = '3D 미리보기 · three.js · ' + fmtInt(info.triangles) + ' tris · ' +
            info.size.x.toFixed(2) + ' × ' + info.size.y.toFixed(2) + ' × ' + info.size.z.toFixed(2) + ' m · 드래그 회전 / 휠 확대';
        }).catch(function (err) {
          els.previewStatus.textContent = '3D 미리보기 실패: ' + (err && err.message ? err.message : err);
        });
        break;
      }
      case 'previewError':
        state.busyPreview = false;
        els.previewStatus.classList.remove('hidden');
        els.previewStatus.textContent = '3D 미리보기 실패: ' + (m.error || '');
        updateActionButtons();
        break;
      case 'downloadStart':
        state.busyDownload = true;
        showProgressBox('다운로드 준비 중…', 5);
        els.progressLog.textContent = '';
        els.resultBox.classList.add('hidden');
        updateActionButtons();
        break;
      case 'downloadProgress':
        if (m.phase === 'download') { showProgressBox('다운로드 중: ' + m.file, 20); addLog('↓ ' + m.file + (m.bytes ? ' (' + fmtBytes(m.bytes) + ')' : '')); }
        else if (m.phase === 'verified') { showProgressBox('SHA-256 검증 완료: ' + m.file, 75); addLog('✓ ' + m.file + ' · ' + fmtBytes(m.bytes) + ' · sha256 ' + str(m.sha256, '').slice(0, 12) + '…'); }
        break;
      case 'downloadDone':
        state.busyDownload = false;
        showProgressBox('다운로드 완료', 100);
        updateActionButtons();
        showDownloadResult(m);
        break;
      case 'downloadError':
        state.busyDownload = false;
        showProgressBox('다운로드 실패', 100);
        updateActionButtons();
        showErrorResult('다운로드 실패', m.error, (m.warnings && m.warnings.length) ? m.warnings.join(' / ') : '');
        break;
      case 'snippetDone':
        els.resultBox.classList.remove('hidden');
        els.resultBox.className = 'result-box ok';
        var label = ({ three: 'Three.js', r3f: 'React Three Fiber', babylon: 'Babylon.js', aframe: 'A-Frame', 'model-viewer': 'HTML <model-viewer>' })[m.framework] || m.framework;
        els.resultBox.innerHTML = '<strong>✅ 코드 스니펫 ' + (m.openedNewDocument ? '새 문서로 열림' : '삽입 완료') + ' — ' + esc(label) + '</strong>' +
          '<div class="row">포맷: ' + esc(m.format) + ' · 경로: <code>' + esc(m.filePath) + '</code></div>' +
          ((m.warnings && m.warnings.length) ? '<div class="row warn">' + esc(m.warnings.join(' ')) + '</div>' : '') +
          '<div class="row">CC BY 4.0 출처 주석이 코드 상단에 포함되었습니다.</div>';
        break;
      case 'snippetError':
        showErrorResult('코드 스니펫 삽입 실패', m.error, (m.warnings && m.warnings.length) ? m.warnings.join(' ') : '');
        break;
      case 'error':
        showErrorResult('오류', m.error, '');
        break;
      default:
        break;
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
    els.refresh.addEventListener('click', function () {
      els.statusText.textContent = '카탈로그 새로고침 중…';
      post({ type: 'refresh' });
    });
    els.grid.addEventListener('click', function (ev) {
      var node = ev.target;
      while (node && node !== els.grid && !(node.classList && node.classList.contains('card'))) { node = node.parentNode; }
      if (node && node !== els.grid && node.getAttribute) { selectAsset(node.getAttribute('data-id')); }
    });
    els.format.addEventListener('change', function () {
      renderFrameworkSelect(els.format.value);
      updateActionButtons();
      if (state.previewOpen) { closePreview(); updateActionButtons(); }
    });
    els.downloadBtn.addEventListener('click', function () {
      if (state.busyDownload || !state.selectedId) { return; }
      post({ type: 'download', id: state.selectedId, format: els.format.value });
    });
    els.previewBtn.addEventListener('click', function () {
      if (state.previewOpen) { closePreview(); updateActionButtons(); return; }
      if (state.busyPreview || !state.selectedId) { return; }
      state.busyPreview = true;
      els.previewStatus.classList.remove('hidden');
      els.previewStatus.textContent = '3D 미리보기용 GLB 준비 중…';
      updateActionButtons();
      post({ type: 'preview', id: state.selectedId });
    });
    els.previewClose.addEventListener('click', function () { closePreview(); updateActionButtons(); });
    els.snippetBtn.addEventListener('click', function () {
      if (!state.selectedId) { return; }
      post({ type: 'insertSnippet', id: state.selectedId, framework: els.framework.value, format: els.format.value });
    });
    els.pageBtn.addEventListener('click', function () {
      if (state.selectedId) { post({ type: 'openPage', id: state.selectedId }); }
    });
    els.copyAttrBtn.addEventListener('click', function () {
      var asset = state.selectedId ? state.byId[state.selectedId] : null;
      if (!asset) { return; }
      var text = summaryFor(asset).attribution;
      var done = function (ok) {
        els.copyAttrBtn.textContent = ok ? '✓ 복사됨' : '복사 실패';
        setTimeout(function () { els.copyAttrBtn.textContent = '출처 문구 복사'; }, 1500);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { done(true); }).catch(function () { done(copyFallback(text)); });
      } else {
        done(copyFallback(text));
      }
    });
  }

  function copyFallback(text) {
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

  function init() {
    els = {
      search: $('search'), category: $('category'), sort: $('sort'), refresh: $('refresh'),
      statusText: $('status-text'), statusMeta: $('status-meta'), grid: $('grid'), empty: $('empty'),
      detail: document.querySelector('.detail'),
      detailEmpty: $('detail-empty'), detailBody: $('detail-body'),
      dThumb: $('d-thumb'), dBadges: $('d-badges'), dTitleKo: $('d-title-ko'), dTitleEn: $('d-title-en'),
      dMeta: $('d-meta'), dDesc: $('d-desc'), dLicense: $('d-license'), dPlanNote: $('d-plan-note'),
      format: $('format'), framework: $('framework'),
      downloadBtn: $('download-btn'), previewBtn: $('preview-btn'), snippetBtn: $('snippet-btn'),
      previewHost: $('preview-host'), previewStatus: $('preview-status'), previewClose: $('preview-close'),
      copyAttrBtn: $('copy-attr-btn'), pageBtn: $('page-btn'),
      progressBox: $('progress-box'), progressLabel: $('progress-label'), progressBar: $('progress-bar'),
      progressLog: $('progress-log'), resultBox: $('result-box')
    };
    bindEvents();
    window.addEventListener('message', function (ev) { handleHostMessage(ev.data); });
    setStatus();
    post({ type: 'ready' });
  }

  global.__DF_TEST__ = { handleHostMessage: handleHostMessage, pure: pure };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})(typeof window !== 'undefined' ? window : this);
