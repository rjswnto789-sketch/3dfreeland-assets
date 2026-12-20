// 3DFreeland Free 3D Assets — Unity Editor plugin (MIT License)
// https://github.com/rjswnto789-sketch/3dfreeland-assets
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace DFreeland.Assets.Editor
{
    /// <summary>
    /// Window &gt; 3DFreeland &gt; Asset Browser
    ///
    /// Searches the live 3DFreeland catalog (Korean/English keyword, category, sort) with an
    /// offline cache in Library/3DFreelandCache/, shows thumbnail + metadata + triangles +
    /// size (m) + CC BY 4.0 license/source, and imports the selected asset into the active
    /// scene in one click (GLB through glTFast, OBJ + MTL fallback).
    /// </summary>
    public sealed class DFreelandBrowserWindow : EditorWindow
    {
        private const string PrefFormat = "DFreeland.Unity.ImportFormat";
        private const string PrefAlign = "DFreeland.Unity.AlignFloor";
        private const string PrefCenter = "DFreeland.Unity.CenterXZ";
        private const string PrefOffline = "DFreeland.Unity.OfflineOnly";
        private const string PrefSort = "DFreeland.Unity.SortMode";
        private const string PrefPlaceAtSelection = "DFreeland.Unity.PlaceAtSelection";

        private static readonly string[] SortModes = { "relevance", "triangles_asc", "triangles_desc", "name", "quality", "newest" };
        private static readonly string[] SortLabels = { "관련도순", "삼각형 적은 순", "삼각형 많은 순", "이름순", "품질 점수순", "최신순" };
        private static readonly string[] FormatLabels = { "자동 (GLB → OBJ 폴백)", "GLB (glTFast 필요)", "OBJ + MTL (폴백)" };

        private sealed class Row
        {
            public Dictionary<string, object> asset;
            public string id;
            public string title;
            public string subtitle;
        }

        private DFreelandApiClient _client;
        private List<Dictionary<string, object>> _results = new List<Dictionary<string, object>>();
        private List<Row> _rows = new List<Row>();
        private List<Dictionary<string, object>> _categories = new List<Dictionary<string, object>>();
        private string[] _categoryLabels = new string[] { "전체" };
        private string[] _categoryIds = new string[] { "" };

        private string _query = "";
        private string _categoryId = "";
        private int _sortIndex = 0;
        private bool _offlineOnly = false;
        private DFreelandImportFormat _formatPref = DFreelandImportFormat.Auto;
        private bool _alignFloor = true;
        private bool _centerXZ = true;
        private bool _placeAtSelection = false;

        private string _lastQuery;
        private string _lastCategory;
        private int _lastSort = -1;
        private Dictionary<string, object> _lastCatalog;

        private int _selectedIndex = -1;
        private string _selectedId;
        private Dictionary<string, object> _selectedAsset;
        private Dictionary<string, object> _selectedSummary;

        private Vector2 _listScroll;
        private Vector2 _detailScroll;
        private Vector2 _descScroll;

        private bool _catalogLoading = false;
        private bool _gltfastInstalled = false;
        private bool _installingGltfast = false;

        private bool _importing = false;
        private DFreelandImportProgress _progress;
        private DFreelandImportResult _lastResult;

        private readonly Dictionary<string, Texture2D> _thumbCache = new Dictionary<string, Texture2D>(StringComparer.Ordinal);
        private readonly HashSet<string> _thumbLoading = new HashSet<string>(StringComparer.Ordinal);
        private readonly HashSet<string> _thumbMissing = new HashSet<string>(StringComparer.Ordinal);

        private string _status = "";
        private MessageType _statusType = MessageType.Info;

        private double _lastRepaintTime = 0.0;

        private GUIStyle _headerTitle, _headerInfo, _badgeOk, _badgeWarn, _wrap, _wrapMini;
        private GUIStyle _rowTitle, _rowSub, _detailTitle, _detailSub, _statKey, _statValue;
        private GUIStyle _centerLabel, _footerInfo, _footerWarn, _footerError, _toolbarTitle;
        private bool _stylesReady = false;

        // ------------------------------------------------------------------
        //  Menu / lifecycle
        // ------------------------------------------------------------------

        [MenuItem("Window/3DFreeland/Asset Browser")]
        public static void Open()
        {
            DFreelandBrowserWindow window = GetWindow<DFreelandBrowserWindow>(false, "3DFreeland Assets", true);
            window.minSize = new Vector2(820f, 520f);
            window.Show();
        }

        private void OnEnable()
        {
            titleContent = new GUIContent("3DFreeland Assets");
            _client = new DFreelandApiClient();
            _query = "";
            _categoryId = "";
            _sortIndex = Mathf.Clamp(EditorPrefs.GetInt(PrefSort, 0), 0, SortModes.Length - 1);
            _formatPref = (DFreelandImportFormat)Mathf.Clamp(EditorPrefs.GetInt(PrefFormat, 0), 0, 2);
            _alignFloor = EditorPrefs.GetBool(PrefAlign, true);
            _centerXZ = EditorPrefs.GetBool(PrefCenter, true);
            _offlineOnly = EditorPrefs.GetBool(PrefOffline, false);
            _placeAtSelection = EditorPrefs.GetBool(PrefPlaceAtSelection, false);
            _gltfastInstalled = DFreelandImporter.IsGltfastInstalled(true);
            _importing = DFreelandImporter.IsBusy;
            _lastCatalog = null;
            _results.Clear();
            _rows.Clear();
            _selectedIndex = -1;
            _selectedId = null;
            _selectedAsset = null;
            _selectedSummary = null;

            if (_client.TryLoadCachedCatalog())
            {
                ShowStatus("오프라인 캐시에서 " + _client.Count + "종을 불러왔습니다 (" + _client.CatalogFetchedAt + ").", MessageType.Info);
            }
            EditorApplication.update += OnEditorUpdate;
            if (!_offlineOnly)
            {
                LoadCatalog(false);
            }
        }

        private void OnDisable()
        {
            EditorApplication.update -= OnEditorUpdate;
            if (_client != null) _client.CancelAll();
            foreach (KeyValuePair<string, Texture2D> kv in _thumbCache)
            {
                if (kv.Value != null) DestroyImmediate(kv.Value);
            }
            _thumbCache.Clear();
            _thumbLoading.Clear();
        }

        private void OnFocus()
        {
            if (!_gltfastInstalled && !_installingGltfast)
            {
                bool nowInstalled = DFreelandImporter.IsGltfastInstalled(true);
                if (nowInstalled != _gltfastInstalled)
                {
                    _gltfastInstalled = nowInstalled;
                    Repaint();
                }
            }
        }

        private void OnEditorUpdate()
        {
            if (_importing || _catalogLoading || _thumbLoading.Count > 0)
            {
                RepaintThrottled();
            }
        }

        private void RepaintThrottled()
        {
            double now = EditorApplication.timeSinceStartup;
            if (now - _lastRepaintTime < 0.08) return;
            _lastRepaintTime = now;
            Repaint();
        }

        private void ShowStatus(string message, MessageType type)
        {
            _status = message ?? "";
            _statusType = type;
        }

        // ------------------------------------------------------------------
        //  Catalog + search state
        // ------------------------------------------------------------------

        private void LoadCatalog(bool force)
        {
            if (_catalogLoading) return;
            _catalogLoading = true;
            _client.LoadCatalog(force, _offlineOnly, OnCatalogLoaded);
        }

        private void OnCatalogLoaded(DFreelandCatalogState state)
        {
            _catalogLoading = false;
            if (state == null) return;
            if (state.ok)
            {
                if (state.error.Length > 0)
                {
                    string prefix = state.fromCache ? "실시간 카탈로그 실패 → 오프라인 캐시 " : "카탈로그 갱신 실패 → 기존 ";
                    ShowStatus(prefix + state.count + "종 유지 (" + state.error + ")", MessageType.Warning);
                }
                else if (state.fromCache)
                {
                    ShowStatus("오프라인 캐시 " + state.count + "종 (" + state.fetchedAt + ")", MessageType.Info);
                }
                else
                {
                    ShowStatus("실시간 카탈로그 " + state.count + "종을 불러왔습니다.", MessageType.Info);
                }
            }
            else
            {
                ShowStatus("카탈로그를 불러오지 못했습니다: " + state.error, MessageType.Error);
            }
            _lastCatalog = null;
            if (this != null) Repaint();
        }

        private void SyncSearchIfNeeded()
        {
            Dictionary<string, object> catalog = _client != null ? _client.Catalog : null;
            if (_results == null) _results = new List<Dictionary<string, object>>();
            if (_query != _lastQuery || _categoryId != _lastCategory || _sortIndex != _lastSort || !ReferenceEquals(catalog, _lastCatalog))
            {
                RunSearch();
            }
        }

        private void RunSearch()
        {
            _lastQuery = _query;
            _lastCategory = _categoryId;
            _lastSort = _sortIndex;
            _lastCatalog = _client.Catalog;
            _results = DFreelandApiClient.Search(_client.Catalog, _query, _categoryId, SortModes[Mathf.Clamp(_sortIndex, 0, SortModes.Length - 1)], 500);
            _rows.Clear();
            for (int i = 0; i < _results.Count; i++) _rows.Add(BuildRow(_results[i]));
            RebuildCategories();

            _selectedSummary = null;
            _selectedAsset = null;
            _selectedIndex = -1;
            if (!string.IsNullOrEmpty(_selectedId))
            {
                for (int i = 0; i < _rows.Count; i++)
                {
                    if (_rows[i].id == _selectedId)
                    {
                        _selectedIndex = i;
                        break;
                    }
                }
            }
            if (_selectedIndex < 0 && _rows.Count > 0)
            {
                SelectIndex(0);
            }
            else if (_selectedIndex >= 0)
            {
                _selectedAsset = _rows[_selectedIndex].asset;
                _selectedSummary = DFreelandApiClient.AssetSummary(_selectedAsset);
                EnsureThumb(_selectedId);
            }
            else
            {
                _selectedId = null;
            }
        }

        private Row BuildRow(Dictionary<string, object> asset)
        {
            var row = new Row();
            row.asset = asset;
            row.id = DFreelandJson.GetString(asset, "id");
            Dictionary<string, object> titles = DFreelandJson.GetObject(asset, "titles");
            string ko = DFreelandJson.GetString(titles, "ko");
            string en = DFreelandJson.GetString(titles, "en");
            row.title = ko.Length > 0 ? ko : (en.Length > 0 ? en : row.id);
            Dictionary<string, object> cat = DFreelandJson.GetObject(asset, "category");
            string catKo = DFreelandJson.GetString(cat, "ko", DFreelandJson.GetString(cat, "id"));
            Dictionary<string, object> specs = DFreelandJson.GetObject(asset, "specs");
            long tri = DFreelandJson.GetLong(specs, "triangles", 0);
            Dictionary<string, object> dims = DFreelandJson.GetObject(specs, "dimensions_m");
            double dx = DFreelandJson.GetDouble(dims, "x", 0.0);
            double dy = DFreelandJson.GetDouble(dims, "y", 0.0);
            double dz = DFreelandJson.GetDouble(dims, "z", 0.0);
            row.subtitle = catKo + " · " + DFreelandApiClient.FormatNumber(tri) + " tris · "
                + dx.ToString("0.00", CultureInfo.InvariantCulture) + "×"
                + dy.ToString("0.00", CultureInfo.InvariantCulture) + "×"
                + dz.ToString("0.00", CultureInfo.InvariantCulture) + " m";
            return row;
        }

        private void RebuildCategories()
        {
            _categories = DFreelandApiClient.CategoriesOf(_client.Catalog);
            List<object> assetList = DFreelandJson.GetArray(_client.Catalog, "assets");
            int total = assetList != null ? assetList.Count : 0;
            _categoryLabels = new string[_categories.Count + 1];
            _categoryIds = new string[_categories.Count + 1];
            _categoryLabels[0] = "전체 (" + total + ")";
            _categoryIds[0] = "";
            for (int i = 0; i < _categories.Count; i++)
            {
                Dictionary<string, object> c = _categories[i];
                string ko = DFreelandJson.GetString(c, "ko");
                string en = DFreelandJson.GetString(c, "en");
                long count = DFreelandJson.GetLong(c, "count", 0);
                _categoryLabels[i + 1] = (ko.Length > 0 ? ko : en) + " (" + count + ")";
                _categoryIds[i + 1] = DFreelandJson.GetString(c, "id");
            }
            bool found = false;
            for (int i = 0; i < _categoryIds.Length; i++)
            {
                if (_categoryIds[i] == (_categoryId ?? ""))
                {
                    found = true;
                    break;
                }
            }
            if (!found) _categoryId = "";
        }

        private int SelectedCategoryIndex()
        {
            for (int i = 0; i < _categoryIds.Length; i++)
            {
                if (_categoryIds[i] == (_categoryId ?? "")) return i;
            }
            return 0;
        }

        private void SelectIndex(int index)
        {
            if (index < 0 || index >= _rows.Count)
            {
                _selectedIndex = -1;
                _selectedId = null;
                _selectedAsset = null;
                _selectedSummary = null;
                return;
            }
            _selectedIndex = index;
            _selectedId = _rows[index].id;
            _selectedAsset = _rows[index].asset;
            _selectedSummary = DFreelandApiClient.AssetSummary(_selectedAsset);
            _detailScroll = Vector2.zero;
            _descScroll = Vector2.zero;
            _lastResult = null;
            EnsureThumb(_selectedId);
        }

        // ------------------------------------------------------------------
        //  Thumbnails (JPEG mirrors in the repo → Library/3DFreelandCache/thumbs)
        // ------------------------------------------------------------------

        private Texture2D GetThumb(string assetId)
        {
            Texture2D tex;
            if (!string.IsNullOrEmpty(assetId) && _thumbCache.TryGetValue(assetId, out tex)) return tex;
            return null;
        }

        private void EnsureThumb(string assetId)
        {
            if (string.IsNullOrEmpty(assetId)) return;
            if (_thumbCache.ContainsKey(assetId) || _thumbLoading.Contains(assetId) || _thumbMissing.Contains(assetId)) return;

            string cachePath = DFreelandApiClient.ThumbCachePath(assetId);
            try
            {
                if (File.Exists(cachePath))
                {
                    byte[] cached = File.ReadAllBytes(cachePath);
                    Texture2D cachedTex = DecodeTexture(cached);
                    if (cachedTex != null)
                    {
                        _thumbCache[assetId] = cachedTex;
                        return;
                    }
                    File.Delete(cachePath);
                }
            }
            catch { /* cache miss → download */ }

            _thumbLoading.Add(assetId);
            string url = DFreelandApiClient.ThumbUrl(assetId);
            DFreelandWebRequest.GetBytes(url, 20, null, delegate(bool ok, byte[] data, string error)
            {
                if (this == null) return;
                _thumbLoading.Remove(assetId);
                if (!ok || data == null || data.Length == 0)
                {
                    _thumbMissing.Add(assetId);
                    Repaint();
                    return;
                }
                Texture2D tex = DecodeTexture(data);
                if (tex == null)
                {
                    _thumbMissing.Add(assetId);
                    Repaint();
                    return;
                }
                try
                {
                    string dir = Path.GetDirectoryName(cachePath);
                    if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
                    File.WriteAllBytes(cachePath, data);
                }
                catch { /* cache is optional */ }
                if (_thumbCache.ContainsKey(assetId)) DestroyImmediate(tex);
                else _thumbCache[assetId] = tex;
                Repaint();
            });
        }

        private static Texture2D DecodeTexture(byte[] bytes)
        {
            if (bytes == null || bytes.Length < 8) return null;
            var tex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
            try
            {
                if (!tex.LoadImage(bytes, false))
                {
                    DestroyImmediate(tex);
                    return null;
                }
            }
            catch
            {
                DestroyImmediate(tex);
                return null;
            }
            tex.name = "DFreelandThumb";
            tex.hideFlags = HideFlags.HideAndDontSave;
            tex.wrapMode = TextureWrapMode.Clamp;
            tex.filterMode = FilterMode.Bilinear;
            return tex;
        }

        // ------------------------------------------------------------------
        //  Styles
        // ------------------------------------------------------------------

        private void InitStyles()
        {
            if (_stylesReady) return;
            _stylesReady = true;

            _toolbarTitle = new GUIStyle(EditorStyles.boldLabel);
            _toolbarTitle.alignment = TextAnchor.MiddleLeft;

            _headerTitle = new GUIStyle(EditorStyles.boldLabel);
            _headerTitle.fontSize = 13;
            _headerTitle.alignment = TextAnchor.MiddleLeft;

            _headerInfo = new GUIStyle(EditorStyles.miniLabel);
            _headerInfo.alignment = TextAnchor.MiddleRight;

            _badgeOk = new GUIStyle(EditorStyles.miniBoldLabel);
            _badgeOk.alignment = TextAnchor.MiddleRight;
            _badgeOk.normal.textColor = new Color(0.35f, 0.85f, 0.45f, 1f);

            _badgeWarn = new GUIStyle(EditorStyles.miniBoldLabel);
            _badgeWarn.alignment = TextAnchor.MiddleRight;
            _badgeWarn.normal.textColor = new Color(0.95f, 0.72f, 0.30f, 1f);

            _wrap = new GUIStyle(EditorStyles.label);
            _wrap.wordWrap = true;
            _wrap.richText = true;

            _wrapMini = new GUIStyle(EditorStyles.miniLabel);
            _wrapMini.wordWrap = true;
            _wrapMini.richText = true;

            _rowTitle = new GUIStyle(EditorStyles.label);
            _rowTitle.fontSize = 12;
            _rowTitle.alignment = TextAnchor.MiddleLeft;
            _rowTitle.clipping = TextClipping.Clip;
            _rowTitle.wordWrap = false;
            _rowTitle.richText = false;

            _rowSub = new GUIStyle(EditorStyles.miniLabel);
            _rowSub.alignment = TextAnchor.MiddleLeft;
            _rowSub.clipping = TextClipping.Clip;
            _rowSub.wordWrap = false;

            _detailTitle = new GUIStyle(EditorStyles.boldLabel);
            _detailTitle.fontSize = 15;
            _detailTitle.wordWrap = true;

            _detailSub = new GUIStyle(EditorStyles.label);
            _detailSub.wordWrap = true;
            _detailSub.fontSize = 11;

            _statKey = new GUIStyle(EditorStyles.miniLabel);
            _statKey.alignment = TextAnchor.UpperLeft;

            _statValue = new GUIStyle(EditorStyles.label);
            _statValue.wordWrap = true;
            _statValue.fontSize = 11;

            _centerLabel = new GUIStyle(EditorStyles.miniLabel);
            _centerLabel.alignment = TextAnchor.MiddleCenter;
            _centerLabel.wordWrap = true;

            _footerInfo = new GUIStyle(EditorStyles.miniLabel);
            _footerInfo.alignment = TextAnchor.MiddleLeft;
            _footerWarn = new GUIStyle(EditorStyles.miniLabel);
            _footerWarn.alignment = TextAnchor.MiddleLeft;
            _footerWarn.normal.textColor = new Color(0.95f, 0.72f, 0.30f, 1f);
            _footerError = new GUIStyle(EditorStyles.miniLabel);
            _footerError.alignment = TextAnchor.MiddleLeft;
            _footerError.normal.textColor = new Color(0.95f, 0.42f, 0.38f, 1f);
        }

        // ------------------------------------------------------------------
        //  OnGUI
        // ------------------------------------------------------------------

        private void OnGUI()
        {
            InitStyles();
            if (_client == null) _client = new DFreelandApiClient();
            SyncSearchIfNeeded();

            DrawHeaderBar();
            EditorGUILayout.BeginHorizontal(GUILayout.ExpandHeight(true));
            DrawListPanel();
            DrawDetailPanel();
            EditorGUILayout.EndHorizontal();
            DrawFooter();
        }

        private void DrawHeaderBar()
        {
            EditorGUILayout.BeginHorizontal(EditorStyles.toolbar);
            GUILayout.Label("3DFreeland — 무료 3D 에셋 브라우저", _toolbarTitle);
            GUILayout.FlexibleSpace();
            if (_client != null && _client.Count > 0)
            {
                string source = _client.CatalogSource == "network" ? "실시간" : "오프라인 캐시";
                GUILayout.Label("카탈로그 " + _client.Count + "종 · " + source, EditorStyles.miniLabel);
                GUILayout.Space(10);
            }
            if (_gltfastInstalled) GUILayout.Label("glTFast 감지됨 · GLB 임포트 가능", _badgeOk);
            else GUILayout.Label("glTFast 미설치 · OBJ 폴백 사용 가능", _badgeWarn);
            EditorGUILayout.EndHorizontal();
        }

        private void DrawToolbar()
        {
            EditorGUILayout.BeginHorizontal(EditorStyles.toolbar);
            GUILayout.Label("검색", EditorStyles.miniLabel, GUILayout.Width(28));
            EditorGUI.BeginChangeCheck();
            string newQuery = EditorGUILayout.TextField(_query, EditorStyles.toolbarTextField, GUILayout.MinWidth(120), GUILayout.ExpandWidth(true));
            if (EditorGUI.EndChangeCheck())
            {
                _query = newQuery;
                _listScroll = Vector2.zero;
            }
            if (GUILayout.Button("×", EditorStyles.toolbarButton, GUILayout.Width(22)))
            {
                _query = "";
                GUI.FocusControl(null);
            }

            int catIndex = SelectedCategoryIndex();
            int newCat = EditorGUILayout.Popup(catIndex, _categoryLabels, EditorStyles.toolbarPopup, GUILayout.Width(120));
            if (newCat != catIndex && newCat >= 0 && newCat < _categoryIds.Length)
            {
                _categoryId = _categoryIds[newCat];
                _listScroll = Vector2.zero;
            }

            int newSort = EditorGUILayout.Popup(_sortIndex, SortLabels, EditorStyles.toolbarPopup, GUILayout.Width(105));
            if (newSort != _sortIndex)
            {
                _sortIndex = newSort;
                EditorPrefs.SetInt(PrefSort, _sortIndex);
            }

            bool newOffline = GUILayout.Toggle(_offlineOnly, "오프라인 캐시만", EditorStyles.toolbarButton, GUILayout.Width(92));
            if (newOffline != _offlineOnly)
            {
                _offlineOnly = newOffline;
                EditorPrefs.SetBool(PrefOffline, _offlineOnly);
                if (_offlineOnly) LoadCatalog(false);
            }

            bool prevEnabled = GUI.enabled;
            GUI.enabled = !_catalogLoading;
            if (GUILayout.Button(_catalogLoading ? "불러오는 중…" : "새로고침", EditorStyles.toolbarButton, GUILayout.Width(70)))
            {
                LoadCatalog(true);
            }
            GUI.enabled = prevEnabled;
            EditorGUILayout.EndHorizontal();
        }

        private void DrawListPanel()
        {
            EditorGUILayout.BeginVertical(GUILayout.Width(310), GUILayout.ExpandHeight(true));
            DrawToolbar();
            string summary = "검색 결과 " + _rows.Count + "종";
            if (!string.IsNullOrEmpty(_query)) summary += " · \"" + _query + "\"";
            GUILayout.Label(summary, EditorStyles.boldLabel);
            _listScroll = EditorGUILayout.BeginScrollView(_listScroll, GUILayout.ExpandHeight(true));
            if (_rows.Count == 0)
            {
                string message = _client.Catalog == null
                    ? "카탈로그를 아직 불러오지 않았습니다. '새로고침'을 누르거나 잠시 기다려 주세요."
                    : "검색 결과가 없습니다. 다른 키워드(한글/영어)나 카테고리를 시도해 보세요.";
                EditorGUILayout.HelpBox(message, MessageType.Info);
            }
            for (int i = 0; i < _rows.Count; i++)
            {
                DrawRow(i);
            }
            EditorGUILayout.EndScrollView();
            EditorGUILayout.EndVertical();
        }

        private void DrawRow(int index)
        {
            Row row = _rows[index];
            bool selected = index == _selectedIndex;
            Rect r = GUILayoutUtility.GetRect(10f, 46f, GUILayout.ExpandWidth(true));
            Event e = Event.current;
            if (e != null && e.type == EventType.Repaint)
            {
                if (selected) EditorGUI.DrawRect(r, new Color(0.17f, 0.36f, 0.72f, 0.45f));
                else if (r.Contains(e.mousePosition)) EditorGUI.DrawRect(r, new Color(1f, 1f, 1f, 0.06f));
                EditorGUI.DrawRect(new Rect(r.x, r.yMax - 1f, r.width, 1f), new Color(0f, 0f, 0f, 0.25f));
            }
            EditorGUIUtility.AddCursorRect(r, MouseCursor.Link);
            if (GUI.Button(r, GUIContent.none, GUIStyle.none))
            {
                if (!selected) SelectIndex(index);
                if (e != null) e.Use();
            }
            GUI.Label(new Rect(r.x + 8f, r.y + 4f, r.width - 16f, 20f), row.title, _rowTitle);
            GUI.Label(new Rect(r.x + 8f, r.y + 24f, r.width - 16f, 18f), row.subtitle, _rowSub);
        }

        private void DrawDetailPanel()
        {
            EditorGUILayout.BeginVertical(GUILayout.ExpandWidth(true), GUILayout.ExpandHeight(true));
            _detailScroll = EditorGUILayout.BeginScrollView(_detailScroll, GUILayout.ExpandHeight(true));
            if (_selectedSummary == null)
            {
                EditorGUILayout.HelpBox(
                    "왼쪽 목록에서 에셋을 선택하세요.\n\n"
                    + "· 검색: 한글·영어 키워드(예: 소파, sofa, CNC), 여러 단어는 모두 포함(AND)\n"
                    + "· 원클릭 임포트: GLB(glTFast) 또는 OBJ + MTL 폴백 → 현재 씬에 바닥 y=0으로 배치\n"
                    + "· 불러온 에셋은 CC BY 4.0(출처: 3DFreeland)입니다.",
                    MessageType.Info);
            }
            else
            {
                DrawDetail(_selectedSummary);
            }
            EditorGUILayout.EndScrollView();
            EditorGUILayout.EndVertical();
        }

        private void DrawDetail(Dictionary<string, object> s)
        {
            string assetId = DFreelandJson.GetString(s, "id");
            string titleKo = DFreelandJson.GetString(s, "title_ko");
            string titleEn = DFreelandJson.GetString(s, "title_en");
            string title = titleKo.Length > 0 ? titleKo : (titleEn.Length > 0 ? titleEn : assetId);

            // ---- thumbnail -------------------------------------------------
            const float thumbHeight = 250f;
            Rect imgRect = GUILayoutUtility.GetRect(10f, thumbHeight, GUILayout.ExpandWidth(true));
            if (Event.current != null && Event.current.type == EventType.Repaint)
            {
                EditorGUI.DrawRect(imgRect, new Color(0.09f, 0.10f, 0.13f, 1f));
            }
            Texture2D tex = GetThumb(assetId);
            if (tex != null)
            {
                float scale = Mathf.Min(imgRect.width / tex.width, imgRect.height / tex.height);
                float w = tex.width * scale;
                float h = tex.height * scale;
                Rect fit = new Rect(imgRect.x + (imgRect.width - w) * 0.5f, imgRect.y + (imgRect.height - h) * 0.5f, w, h);
                if (Event.current != null && Event.current.type == EventType.Repaint)
                {
                    GUI.DrawTexture(fit, tex, ScaleMode.ScaleToFit, true);
                }
            }
            else
            {
                string placeholder = _thumbLoading.Contains(assetId) ? "미리보기 불러오는 중…" : "미리보기 이미지 없음";
                GUI.Label(new Rect(imgRect.x + 8f, imgRect.y, imgRect.width - 16f, imgRect.height), placeholder, _centerLabel);
            }

            GUILayout.Space(6);
            GUILayout.Label(title, _detailTitle);
            if (titleEn.Length > 0 && titleEn != title) GUILayout.Label(titleEn, _detailSub);
            GUILayout.Label("ID  " + assetId + "   ·   " + DFreelandJson.GetString(s, "category_ko") + " (" + DFreelandJson.GetString(s, "category_id") + ")", EditorStyles.miniLabel);

            // ---- specs -----------------------------------------------------
            long triangles = DFreelandJson.GetLong(s, "triangles", 0);
            long meshes = DFreelandJson.GetLong(s, "meshes", 0);
            long materials = DFreelandJson.GetLong(s, "materials", 0);
            double dx = DFreelandJson.GetDouble(s, "dim_x", 0.0);
            double dy = DFreelandJson.GetDouble(s, "dim_y", 0.0);
            double dz = DFreelandJson.GetDouble(s, "dim_z", 0.0);
            long texSets = DFreelandJson.GetLong(s, "texture_sets_count", 0);
            long quality = DFreelandJson.GetLong(s, "quality", -1);
            List<string> formats = s.ContainsKey("formats") ? s["formats"] as List<string> : null;

            DrawStat("삼각형", DFreelandApiClient.FormatNumber(triangles) + " tris");
            DrawStat("메시 · 재질", DFreelandApiClient.FormatNumber(meshes) + " meshes · " + DFreelandApiClient.FormatNumber(materials) + " materials");
            DrawStat("크기 (m)", "가로 " + dx.ToString("0.00", CultureInfo.InvariantCulture) + " × 깊이 " + dy.ToString("0.00", CultureInfo.InvariantCulture) + " × 높이 " + dz.ToString("0.00", CultureInfo.InvariantCulture) + " m");
            DrawStat("텍스처", DFreelandJson.GetString(s, "texture_resolution", "-") + " PBR" + (texSets > 0 ? " · " + texSets + "세트" : ""));
            DrawStat("포맷", formats != null && formats.Count > 0 ? string.Join(", ", formats.ToArray()) : "-");
            DrawStat("품질 점수", quality >= 0 ? quality.ToString(CultureInfo.InvariantCulture) + " / 100" : "-");
            DrawStat("갱신일", DFreelandJson.GetString(s, "updated_at", "-"));

            GUILayout.Space(4);

            // ---- license / source -----------------------------------------
            EditorGUILayout.BeginVertical(EditorStyles.helpBox);
            GUILayout.Label("<b>라이선스  " + DFreelandJson.GetString(s, "license_id", "CC BY 4.0") + "</b> — 상업 이용·개작·재배포 가능, 출처 표시 필요", _wrap);
            GUILayout.Label("제작  " + DFreelandJson.GetString(s, "author", DFreelandApiClient.Author) + "   ·   출처  " + DFreelandJson.GetString(s, "license_attribution", "3DFreeland"), _wrapMini);
            EditorGUILayout.BeginHorizontal();
            if (GUILayout.Button("라이선스 전문 (CC BY 4.0)", GUILayout.Width(170)))
            {
                Application.OpenURL(DFreelandJson.GetString(s, "license_url", DFreelandApiClient.LicenseUrl));
            }
            if (GUILayout.Button("3DFreeland 에셋 페이지 열기", GUILayout.Width(190)))
            {
                Application.OpenURL(DFreelandJson.GetString(s, "page_url", DFreelandApiClient.SiteUrl));
            }
            if (GUILayout.Button("출처 문구 복사", GUILayout.Width(110)))
            {
                EditorGUIUtility.systemCopyBuffer = BuildAttribution(s);
                ShowStatus("CC BY 4.0 출처 문구를 클립보드에 복사했습니다.", MessageType.Info);
            }
            EditorGUILayout.EndHorizontal();
            EditorGUILayout.EndVertical();

            // ---- description ----------------------------------------------
            string descKo = DFreelandJson.GetString(s, "description_ko");
            string descEn = DFreelandJson.GetString(s, "description_en");
            string desc = descKo.Length > 0 ? descKo : descEn;
            if (desc.Length > 0)
            {
                GUILayout.Label("설명", EditorStyles.boldLabel);
                _descScroll = EditorGUILayout.BeginScrollView(_descScroll, GUILayout.Height(88));
                GUILayout.Label(desc, _wrap);
                EditorGUILayout.EndScrollView();
            }

            GUILayout.Space(4);

            // ---- one-click import -----------------------------------------
            EditorGUILayout.BeginVertical(EditorStyles.helpBox);
            GUILayout.Label("원클릭 임포트", EditorStyles.boldLabel);
            EditorGUILayout.BeginHorizontal();
            GUILayout.Label("포맷", GUILayout.Width(34));
            int newFormat = EditorGUILayout.Popup((int)_formatPref, FormatLabels, GUILayout.Width(200));
            if (newFormat != (int)_formatPref)
            {
                _formatPref = (DFreelandImportFormat)newFormat;
                EditorPrefs.SetInt(PrefFormat, (int)_formatPref);
            }
            GUILayout.FlexibleSpace();
            string resolved = DFreelandImporter.ResolveFormat(s, _formatPref, _gltfastInstalled);
            string resolvedText;
            if (resolved.Length == 0) resolvedText = "지원 포맷 없음";
            else if (resolved == "GLB") resolvedText = _gltfastInstalled ? "→ GLB (glTFast)" : "→ GLB · glTFast 필요";
            else resolvedText = "→ OBJ + MTL (Unity 기본 임포터)";
            GUILayout.Label(resolvedText, EditorStyles.miniLabel);
            EditorGUILayout.EndHorizontal();

            bool newAlign = EditorGUILayout.ToggleLeft("바닥 y=0 정렬 (에셋 최저점을 배치점 바닥에 맞춤)", _alignFloor);
            if (newAlign != _alignFloor)
            {
                _alignFloor = newAlign;
                EditorPrefs.SetBool(PrefAlign, _alignFloor);
            }
            bool newCenter = EditorGUILayout.ToggleLeft("가로·세로 중심을 배치점(x/z)에 맞춤", _centerXZ);
            if (newCenter != _centerXZ)
            {
                _centerXZ = newCenter;
                EditorPrefs.SetBool(PrefCenter, _centerXZ);
            }
            bool newPlace = EditorGUILayout.ToggleLeft("선택한 오브젝트 위치에 배치 (꺼짐: 월드 원점)", _placeAtSelection);
            if (newPlace != _placeAtSelection)
            {
                _placeAtSelection = newPlace;
                EditorPrefs.SetBool(PrefPlaceAtSelection, _placeAtSelection);
            }

            if (resolved == "GLB" && !_gltfastInstalled)
            {
                EditorGUILayout.HelpBox(
                    "glTFast 패키지가 설치되어 있지 않습니다. Unity 기본 임포터는 GLB를 읽지 못하므로 GLB 임포트에는 glTFast(com.unity.cloud.gltfast)가 필요합니다.\n"
                    + (DFreelandJson.GetBool(s, "has_obj", false)
                        ? "이 에셋은 OBJ + MTL + 2K 텍스처 폴백이 가능합니다 — 포맷을 'OBJ + MTL (폴백)'로 바꾸거나 자동 모드를 사용하세요."
                        : "이 에셋은 GLB만 제공합니다 — glTFast를 설치하거나 GLB 파일만 저장할 수 있습니다."),
                    MessageType.Warning);
                EditorGUILayout.BeginHorizontal();
                bool prev = GUI.enabled;
                GUI.enabled = !_installingGltfast;
                if (GUILayout.Button(_installingGltfast ? "glTFast 설치 중…" : "glTFast 설치 (com.unity.cloud.gltfast)", GUILayout.Width(280)))
                {
                    InstallGltfast();
                }
                GUI.enabled = prev;
                if (GUILayout.Button("다시 확인", GUILayout.Width(80)))
                {
                    _gltfastInstalled = DFreelandImporter.IsGltfastInstalled(true);
                    Repaint();
                }
                EditorGUILayout.EndHorizontal();
            }

            GUILayout.Space(2);
            EditorGUILayout.BeginHorizontal();
            bool prevEnabled = GUI.enabled;
            GUI.enabled = !_importing;
            string buttonLabel = resolved == "GLB" ? "원클릭 임포트 (GLB → 씬 배치)" : "원클릭 임포트 (OBJ → 씬 배치)";
            if (GUILayout.Button(buttonLabel, GUILayout.Height(32)))
            {
                StartImport(s);
            }
            GUI.enabled = prevEnabled;
            if (_importing && GUILayout.Button("취소", GUILayout.Width(56), GUILayout.Height(32)))
            {
                DFreelandImporter.CancelCurrent();
            }
            EditorGUILayout.EndHorizontal();

            if (_importing)
            {
                string progressText = _progress != null && !string.IsNullOrEmpty(_progress.message) ? _progress.message : "임포트 중…";
                float ratio = _progress != null ? Mathf.Clamp01(_progress.ratio) : 0f;
                Rect pr = GUILayoutUtility.GetRect(10f, 18f, GUILayout.ExpandWidth(true));
                EditorGUI.ProgressBar(pr, ratio, progressText);
            }

            if (!_importing && _lastResult != null && _lastResult.assetId == assetId)
            {
                EditorGUILayout.HelpBox(_lastResult.message, _lastResult.ok ? MessageType.Info : (_lastResult.needsGltfast ? MessageType.Warning : MessageType.Error));
                EditorGUILayout.BeginHorizontal();
                if (_lastResult.placedObject != null && GUILayout.Button("씬에서 선택", GUILayout.Width(90)))
                {
                    Selection.activeGameObject = _lastResult.placedObject;
                    EditorGUIUtility.PingObject(_lastResult.placedObject);
                }
                if (!string.IsNullOrEmpty(_lastResult.assetPath) && GUILayout.Button("폴더에서 보기", GUILayout.Width(100)))
                {
                    EditorUtility.RevealInFinder(_lastResult.assetPath);
                }
                if (_lastResult.needsGltfast && GUILayout.Button("glTFast 설치", GUILayout.Width(100)))
                {
                    InstallGltfast();
                }
                EditorGUILayout.EndHorizontal();
            }
            EditorGUILayout.EndVertical();
        }

        private void DrawStat(string label, string value)
        {
            EditorGUILayout.BeginHorizontal();
            GUILayout.Label(label, _statKey, GUILayout.Width(84));
            GUILayout.Label(value ?? "-", _statValue, GUILayout.ExpandWidth(true));
            EditorGUILayout.EndHorizontal();
        }

        private static string BuildAttribution(Dictionary<string, object> s)
        {
            string ko = DFreelandJson.GetString(s, "title_ko");
            string en = DFreelandJson.GetString(s, "title_en");
            string title = ko.Length > 0 ? ko : en;
            if (ko.Length > 0 && en.Length > 0 && ko != en) title += " (" + en + ")";
            return "\"" + title + "\" by " + DFreelandJson.GetString(s, "author", DFreelandApiClient.Author)
                + " — " + DFreelandJson.GetString(s, "license_id", "CC BY 4.0")
                + " (" + DFreelandJson.GetString(s, "license_url", DFreelandApiClient.LicenseUrl) + "), source: 3DFreeland "
                + DFreelandJson.GetString(s, "page_url");
        }

        private void DrawFooter()
        {
            EditorGUILayout.BeginHorizontal(EditorStyles.toolbar);
            GUIStyle style = _statusType == MessageType.Error ? _footerError : (_statusType == MessageType.Warning ? _footerWarn : _footerInfo);
            string text = string.IsNullOrEmpty(_status)
                ? "3DFreeland Unity Plugin v" + DFreelandApiClient.AddonVersion + " · 코드 MIT · 에셋 CC BY 4.0 (출처: 3DFreeland)"
                : _status;
            GUILayout.Label(text, style, GUILayout.ExpandWidth(true));
            EditorGUILayout.EndHorizontal();
        }

        // ------------------------------------------------------------------
        //  Import actions
        // ------------------------------------------------------------------

        private void StartImport(Dictionary<string, object> s)
        {
            if (_importing || s == null) return;
            string resolved = DFreelandImporter.ResolveFormat(s, _formatPref, _gltfastInstalled);
            if (resolved.Length == 0)
            {
                ShowStatus("이 에셋은 지원되는 GLB/OBJ 파일이 없습니다.", MessageType.Warning);
                return;
            }
            if (resolved == "GLB" && !_gltfastInstalled)
            {
                bool hasObj = DFreelandJson.GetBool(s, "has_obj", false);
                if (hasObj)
                {
                    int choice = EditorUtility.DisplayDialogComplex(
                        "glTFast가 필요합니다",
                        "GLB 임포트에는 glTFast 패키지(com.unity.cloud.gltfast)가 필요합니다.\n\n· glTFast 설치: Package Manager에 패키지를 추가합니다.\n· OBJ 폴백으로 임포트: OBJ + MTL + 2K 텍스처를 내려받아 Unity 기본 임포터로 배치합니다(텍스처 연결은 OBJ/MTL 기준).",
                        "glTFast 설치", "취소", "OBJ 폴백으로 임포트");
                    if (choice == 0) { InstallGltfast(); return; }
                    if (choice == 2) { RunImport(s, DFreelandImportFormat.Obj); return; }
                    return;
                }
                int onlyGlb = EditorUtility.DisplayDialogComplex(
                    "glTFast가 필요합니다",
                    "이 에셋은 GLB만 제공합니다. glTFast 패키지를 설치하면 임포트할 수 있습니다.\n지금 GLB 파일을 내려받아 Assets/3DFreeland/에 검증·저장할까요?",
                    "glTFast 설치", "취소", "GLB 파일만 저장");
                if (onlyGlb == 0) { InstallGltfast(); return; }
                if (onlyGlb == 2) { RunImport(s, DFreelandImportFormat.Glb); return; }
                return;
            }
            RunImport(s, _formatPref);
        }

        private void RunImport(Dictionary<string, object> s, DFreelandImportFormat preferred)
        {
            if (_importing) return;
            Vector3 placement = Vector3.zero;
            if (_placeAtSelection && Selection.activeGameObject != null)
            {
                placement = Selection.activeGameObject.transform.position;
            }
            _importing = true;
            _lastResult = null;
            _progress = new DFreelandImportProgress();
            _progress.message = "임포트 준비 중…";
            _progress.ratio = 0.01f;
            Repaint();

            DFreelandImporter.Import(_selectedAsset, s, preferred, _alignFloor, _centerXZ, placement,
                delegate(DFreelandImportProgress p)
                {
                    if (this == null) return;
                    _progress = p;
                    RepaintThrottled();
                },
                delegate(DFreelandImportResult r)
                {
                    if (this == null) return;
                    _importing = false;
                    _progress = null;
                    _lastResult = r;
                    if (r.ok) ShowStatus(r.message, MessageType.Info);
                    else if (r.cancelled) ShowStatus("임포트를 취소했습니다.", MessageType.Warning);
                    else ShowStatus(r.message, r.needsGltfast ? MessageType.Warning : MessageType.Error);
                    Repaint();
                });
            if (!DFreelandImporter.IsBusy) _importing = false;
        }

        private void InstallGltfast()
        {
            if (_installingGltfast) return;
            _installingGltfast = true;
            ShowStatus("Package Manager에서 glTFast(com.unity.cloud.gltfast)를 설치하는 중…", MessageType.Info);
            DFreelandImporter.InstallGltfast(delegate(bool ok, string error)
            {
                if (this == null) return;
                _installingGltfast = false;
                _gltfastInstalled = DFreelandImporter.IsGltfastInstalled(true);
                if (ok) ShowStatus("glTFast 설치 완료 — 이제 GLB를 원클릭으로 임포트할 수 있습니다.", MessageType.Info);
                else ShowStatus("glTFast 설치 실패: " + error + " — Package Manager에서 수동으로 com.unity.cloud.gltfast를 추가해 보세요.", MessageType.Error);
                Repaint();
            });
            Repaint();
        }
    }
}
