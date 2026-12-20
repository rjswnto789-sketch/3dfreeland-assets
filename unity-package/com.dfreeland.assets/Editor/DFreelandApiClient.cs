// 3DFreeland Free 3D Assets — Unity Editor plugin (MIT License)
// https://github.com/rjswnto789-sketch/3dfreeland-assets
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using UnityEditor;
using UnityEngine;
using UnityEngine.Networking;

namespace DFreeland.Assets.Editor
{
    /// <summary>Result of a catalog load (network or offline cache).</summary>
    public sealed class DFreelandCatalogState
    {
        public bool ok;
        public string source = "";   // "network" | "cache" | ""
        public int count;
        public string fetchedAt = "";
        public string error = "";

        public bool fromCache { get { return source == "cache"; } }
    }

    /// <summary>
    /// Non-blocking UnityWebRequest wrapper driven by <see cref="EditorApplication.update"/>.
    /// Downloads either into memory (catalog, thumbnails) or straight to a file
    /// (GLB / OBJ / MTL / textures ZIP).
    /// </summary>
    public sealed class DFreelandWebRequest
    {
        private UnityWebRequest _request;
        private readonly string _destPath;
        private readonly Action<float> _onProgress;
        private readonly Action<bool, byte[], string> _onBytes;
        private readonly Action<bool, long, string> _onFile;
        private readonly DateTime _deadline;
        private bool _finished;

        private DFreelandWebRequest(UnityWebRequest request, int timeoutSeconds, string destPath,
            Action<float> onProgress, Action<bool, byte[], string> onBytes, Action<bool, long, string> onFile)
        {
            _request = request;
            _destPath = destPath;
            _onProgress = onProgress;
            _onBytes = onBytes;
            _onFile = onFile;
            _deadline = DateTime.UtcNow.AddSeconds(Math.Max(5, timeoutSeconds) + 20);
        }

        public bool IsFinished { get { return _finished; } }

        /// <summary>GET a URL into memory. onDone(ok, bytes, error).</summary>
        public static DFreelandWebRequest GetBytes(string url, int timeoutSeconds, Action<float> onProgress, Action<bool, byte[], string> onDone)
        {
            UnityWebRequest req = null;
            try
            {
                req = UnityWebRequest.Get(url);
                req.timeout = timeoutSeconds;
                req.SetRequestHeader("User-Agent", DFreelandApiClient.UserAgent);
                var job = new DFreelandWebRequest(req, timeoutSeconds, null, onProgress, onDone, null);
                job.Start();
                return job;
            }
            catch (Exception ex)
            {
                if (req != null)
                {
                    try { req.Dispose(); } catch { /* ignore */ }
                }
                if (onDone != null) onDone(false, null, ex.Message);
                return null;
            }
        }

        /// <summary>GET a URL directly into a file. onDone(ok, bytesWritten, error).</summary>
        public static DFreelandWebRequest GetFile(string url, string destPath, int timeoutSeconds, Action<float> onProgress, Action<bool, long, string> onDone)
        {
            UnityWebRequest req = null;
            try
            {
                string dir = Path.GetDirectoryName(destPath);
                if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
                if (File.Exists(destPath)) File.Delete(destPath);
                req = new UnityWebRequest(url, UnityWebRequest.kHttpVerbGET, new DownloadHandlerFile(destPath), null);
                req.timeout = timeoutSeconds;
                req.SetRequestHeader("User-Agent", DFreelandApiClient.UserAgent);
                var job = new DFreelandWebRequest(req, timeoutSeconds, destPath, onProgress, null, onDone);
                job.Start();
                return job;
            }
            catch (Exception ex)
            {
                if (req != null)
                {
                    try { req.Dispose(); } catch { /* ignore */ }
                }
                if (onDone != null) onDone(false, 0, ex.Message);
                return null;
            }
        }

        private void Start()
        {
            try
            {
                _request.SendWebRequest();
            }
            catch (Exception ex)
            {
                Complete(false, null, 0, ex.Message);
                return;
            }
            EditorApplication.update += Tick;
        }

        /// <summary>Abort without invoking the completion callback.</summary>
        public void Cancel()
        {
            if (_finished) return;
            _finished = true;
            EditorApplication.update -= Tick;
            DisposeRequest(true);
        }

        private void DisposeRequest(bool abort)
        {
            if (_request == null) return;
            try
            {
                if (abort) _request.Abort();
            }
            catch { /* ignore */ }
            try { _request.Dispose(); } catch { /* ignore */ }
            _request = null;
        }

        private void Tick()
        {
            if (_finished)
            {
                EditorApplication.update -= Tick;
                return;
            }
            if (_request == null)
            {
                Complete(false, null, 0, "요청이 준비되지 않았습니다");
                return;
            }
            float progress = _request.downloadProgress;
            if (_onProgress != null && progress >= 0f)
            {
                try { _onProgress(Mathf.Clamp01(progress)); } catch { /* ignore */ }
            }
            if (DateTime.UtcNow > _deadline)
            {
                DisposeRequest(true);
                Complete(false, null, 0, "응답 시간 초과");
                return;
            }
            if (!_request.isDone) return;

            if (_request.result == UnityWebRequest.Result.Success)
            {
                if (_onBytes != null)
                {
                    byte[] data = _request.downloadHandler != null ? _request.downloadHandler.data : null;
                    DisposeRequest(false);
                    Complete(true, data, 0, "");
                }
                else
                {
                    long size = 0;
                    try
                    {
                        if (!string.IsNullOrEmpty(_destPath) && File.Exists(_destPath)) size = new FileInfo(_destPath).Length;
                    }
                    catch { /* ignore */ }
                    DisposeRequest(false);
                    Complete(true, null, size, "");
                }
                return;
            }

            string message;
            if (_request.result == UnityWebRequest.Result.ProtocolError)
            {
                message = "HTTP " + _request.responseCode;
            }
            else if (_request.result == UnityWebRequest.Result.ConnectionError)
            {
                string detail = _request.error ?? "";
                message = detail.Length > 0 ? ("네트워크 연결 실패: " + detail) : "네트워크 연결 실패";
            }
            else
            {
                message = string.IsNullOrEmpty(_request.error) ? ("요청 실패 (" + _request.result + ")") : _request.error;
            }
            DisposeRequest(false);
            Complete(false, null, 0, message);
        }

        private void Complete(bool ok, byte[] data, long size, string error)
        {
            if (_finished) return;
            _finished = true;
            EditorApplication.update -= Tick;
            DisposeRequest(false);
            try
            {
                if (ok)
                {
                    if (_onBytes != null) _onBytes(true, data, "");
                    if (_onFile != null) _onFile(true, size, "");
                }
                else
                {
                    if (_onBytes != null) _onBytes(false, null, error ?? "네트워크 오류");
                    if (_onFile != null) _onFile(false, 0, error ?? "네트워크 오류");
                }
            }
            catch (Exception ex)
            {
                Debug.LogError("[3DFreeland] 요청 콜백 오류: " + ex);
            }
        }
    }

    /// <summary>
    /// 3DFreeland catalog client for the Unity Editor plugin.
    ///
    /// * loads <c>api/v1/assets.json</c> (network) and keeps an offline copy in
    ///   <c>Library/3DFreelandCache/</c>
    /// * Korean/English keyword + category + sort search
    /// * picks GLB (GitHub Release, else web GLB) and OBJ + MTL + textures ZIP files
    /// * downloads and verifies files (byte size + SHA-256)
    /// </summary>
    public sealed class DFreelandApiClient
    {
        public const string AddonVersion = "1.0.0";
        public const string ApiUrl = "https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json";
        public const string RawBase = "https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main";
        public const string SiteUrl = "https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site";
        public const string RepoUrl = "https://github.com/rjswnto789-sketch/3dfreeland-assets";
        public const string LicenseUrl = "https://creativecommons.org/licenses/by/4.0/";
        public const string Attribution = "3DFreeland — https://hanpan-rest-arcade.blogspot.com/";
        public const string Author = "최건주 (3DFreeland)";
        public const string CacheDir = "Library/3DFreelandCache";
        public const string ImportDir = "Assets/3DFreeland";
        public const string ThumbsRepoPath = "/catalog/thumbs-jpg/";
        public const string UserAgent = "3DFreeland-Unity-Editor/" + AddonVersion;

        public Dictionary<string, object> Catalog { get; private set; }
        public string CatalogSource { get; private set; }       // "", "network", "cache"
        public string CatalogFetchedAt { get; private set; }
        public string LastError { get; private set; }
        public bool Loading { get; private set; }

        private DFreelandWebRequest _catalogRequest;

        public DFreelandApiClient()
        {
            CatalogSource = "";
            CatalogFetchedAt = "";
            LastError = "";
        }

        public int Count
        {
            get
            {
                List<object> list = DFreelandJson.GetArray(Catalog, "assets");
                return list != null ? list.Count : 0;
            }
        }

        // ------------------------------------------------------------------
        //  Catalog loading + offline cache
        // ------------------------------------------------------------------

        public DFreelandCatalogState Snapshot(string source, string error)
        {
            var state = new DFreelandCatalogState();
            state.source = source ?? CatalogSource ?? "";
            state.count = Count;
            state.fetchedAt = CatalogFetchedAt ?? "";
            state.error = error ?? "";
            state.ok = Catalog != null && state.count > 0;
            return state;
        }

        public static bool TryParseCatalog(string text, out Dictionary<string, object> catalog)
        {
            catalog = null;
            object parsed;
            string error;
            if (!DFreelandJson.TryParse(text, out parsed, out error)) return false;
            var dict = parsed as Dictionary<string, object>;
            if (dict == null) return false;
            List<object> assets = DFreelandJson.GetArray(dict, "assets");
            if (assets == null) return false;
            catalog = dict;
            return true;
        }

        /// <summary>Synchronous read of Library/3DFreelandCache/assets.json.</summary>
        public bool TryLoadCachedCatalog()
        {
            string path = CacheDir + "/assets.json";
            if (!File.Exists(path)) return false;
            string text;
            try
            {
                text = File.ReadAllText(path, Encoding.UTF8);
            }
            catch
            {
                return false;
            }
            Dictionary<string, object> data;
            if (!TryParseCatalog(text, out data)) return false;
            Catalog = data;
            CatalogSource = "cache";
            CatalogFetchedAt = ReadCacheFetchedAt(path);
            LastError = "";
            return true;
        }

        private static string ReadCacheFetchedAt(string catalogPath)
        {
            try
            {
                string metaPath = CacheDir + "/assets.meta.json";
                if (File.Exists(metaPath))
                {
                    object parsed;
                    string error;
                    if (DFreelandJson.TryParse(File.ReadAllText(metaPath, Encoding.UTF8), out parsed, out error))
                    {
                        var meta = parsed as Dictionary<string, object>;
                        string fetched = DFreelandJson.GetString(meta, "fetched_at");
                        if (fetched.Length > 0) return fetched;
                    }
                }
                return File.GetLastWriteTimeUtc(catalogPath).ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture);
            }
            catch
            {
                return "";
            }
        }

        private void SaveCatalogCache(string text, int count)
        {
            try
            {
                Directory.CreateDirectory(CacheDir);
                File.WriteAllText(CacheDir + "/assets.json", text, new UTF8Encoding(false));
                string fetched = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture);
                var meta = new Dictionary<string, object>();
                meta["api_url"] = ApiUrl;
                meta["fetched_at"] = fetched;
                meta["count"] = count;
                meta["addon_version"] = AddonVersion;
                File.WriteAllText(CacheDir + "/assets.meta.json", DFreelandJson.Stringify(meta), new UTF8Encoding(false));
            }
            catch (Exception ex)
            {
                Debug.LogWarning("[3DFreeland] 카탈로그 캐시 저장 실패: " + ex.Message);
            }
        }

        /// <summary>
        /// Load the live catalog. Falls back to the offline cache on failure.
        /// Callback runs on the editor main thread (synchronously when cached).
        /// </summary>
        public DFreelandWebRequest LoadCatalog(bool force, bool offline, Action<DFreelandCatalogState> onDone)
        {
            if (!force && Catalog != null && CatalogSource == "network")
            {
                if (onDone != null) onDone(Snapshot("network", ""));
                return null;
            }
            if (offline)
            {
                if (Catalog == null || CatalogSource != "cache") TryLoadCachedCatalog();
                string err = Catalog != null ? "" : "오프라인 캐시가 없습니다. '새로고침'으로 온라인 카탈로그를 받아 오세요.";
                LastError = err;
                if (onDone != null) onDone(Snapshot(Catalog != null ? "cache" : "", err));
                return null;
            }
            if (Loading)
            {
                if (onDone != null) onDone(Snapshot(CatalogSource, LastError));
                return _catalogRequest;
            }

            Loading = true;
            LastError = "";
            _catalogRequest = DFreelandWebRequest.GetBytes(ApiUrl, 25, null, delegate(bool ok, byte[] data, string error)
            {
                _catalogRequest = null;
                Loading = false;
                string failure = error ?? "";
                if (ok && data != null && data.Length > 0)
                {
                    string text = Encoding.UTF8.GetString(data);
                    Dictionary<string, object> parsed;
                    if (TryParseCatalog(text, out parsed))
                    {
                        Catalog = parsed;
                        CatalogSource = "network";
                        CatalogFetchedAt = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture);
                        LastError = "";
                        SaveCatalogCache(text, Count);
                        if (onDone != null) onDone(Snapshot("network", ""));
                        return;
                    }
                    failure = "카탈로그 JSON 형식이 올바르지 않습니다";
                }
                if (failure.Length == 0) failure = "네트워크 오류";
                LastError = failure;
                if (Catalog == null)
                {
                    TryLoadCachedCatalog();
                }
                if (onDone != null) onDone(Snapshot(CatalogSource, failure));
            });
            return _catalogRequest;
        }

        public void CancelAll()
        {
            if (_catalogRequest != null)
            {
                _catalogRequest.Cancel();
                _catalogRequest = null;
            }
            Loading = false;
        }

        // ------------------------------------------------------------------
        //  Static helpers (pure logic, unit-testable)
        // ------------------------------------------------------------------

        public static string SafeFileName(string text)
        {
            if (string.IsNullOrEmpty(text)) return "asset";
            var sb = new StringBuilder(text.Length);
            for (int i = 0; i < text.Length; i++)
            {
                char ch = text[i];
                bool ok = (ch >= '0' && ch <= '9') || (ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || ch == '.' || ch == '_' || ch == '-';
                sb.Append(ok ? ch : '_');
            }
            return sb.Length > 0 ? sb.ToString() : "asset";
        }

        public static string FormatBytes(long n)
        {
            if (n >= 1048576L) return (n / 1048576.0).ToString("0.0", CultureInfo.InvariantCulture) + " MB";
            if (n >= 1024L) return (n / 1024.0).ToString("0", CultureInfo.InvariantCulture) + " KB";
            return n.ToString(CultureInfo.InvariantCulture) + " B";
        }

        public static string FormatNumber(long n)
        {
            return n.ToString("N0", CultureInfo.InvariantCulture);
        }

        public static string ThumbUrl(string assetId)
        {
            return RawBase + ThumbsRepoPath + Uri.EscapeDataString(assetId ?? "") + ".jpg";
        }

        public static string ThumbCachePath(string assetId)
        {
            return CacheDir + "/thumbs/" + SafeFileName(assetId) + ".jpg";
        }

        public static string VerifyRecordPath(string assetId)
        {
            return CacheDir + "/verify/" + SafeFileName(assetId) + ".json";
        }

        public static string DownloadsDir
        {
            get { return CacheDir + "/downloads"; }
        }

        public static string Sha256Hex(byte[] data)
        {
            using (SHA256 sha = SHA256.Create())
            {
                return ToHex(sha.ComputeHash(data ?? new byte[0]));
            }
        }

        public static string Sha256HexFile(string path)
        {
            using (SHA256 sha = SHA256.Create())
            using (FileStream stream = File.OpenRead(path))
            {
                return ToHex(sha.ComputeHash(stream));
            }
        }

        private static string ToHex(byte[] hash)
        {
            var sb = new StringBuilder(hash.Length * 2);
            for (int i = 0; i < hash.Length; i++) sb.Append(hash[i].ToString("x2", CultureInfo.InvariantCulture));
            return sb.ToString();
        }

        /// <summary>SHA-256 recorded for a web GLB (no catalog hash) after the first verified download.</summary>
        public static string ReadRecordedHash(string assetId)
        {
            string path = VerifyRecordPath(assetId);
            try
            {
                if (!File.Exists(path)) return "";
                object parsed;
                string error;
                if (!DFreelandJson.TryParse(File.ReadAllText(path, Encoding.UTF8), out parsed, out error)) return "";
                return DFreelandJson.GetString(parsed as Dictionary<string, object>, "sha256");
            }
            catch
            {
                return "";
            }
        }

        public static void SaveVerifyRecord(string assetId, string source, string url, long bytes, string sha256)
        {
            try
            {
                Directory.CreateDirectory(CacheDir + "/verify");
                var rec = new Dictionary<string, object>();
                rec["asset_id"] = assetId;
                rec["source"] = source ?? "";
                rec["url"] = url ?? "";
                rec["bytes"] = bytes;
                rec["sha256"] = sha256 ?? "";
                rec["checked_at"] = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture);
                rec["addon_version"] = AddonVersion;
                File.WriteAllText(VerifyRecordPath(assetId), DFreelandJson.Stringify(rec), new UTF8Encoding(false));
            }
            catch (Exception ex)
            {
                Debug.LogWarning("[3DFreeland] 검증 기록 저장 실패: " + ex.Message);
            }
        }

        // ------------------------------------------------------------------
        //  Categories
        // ------------------------------------------------------------------

        public static List<Dictionary<string, object>> CategoriesOf(Dictionary<string, object> catalog)
        {
            var output = new List<Dictionary<string, object>>();
            if (catalog == null) return output;
            var counts = new Dictionary<string, int>(StringComparer.Ordinal);
            var derived = new Dictionary<string, Dictionary<string, object>>(StringComparer.Ordinal);
            List<object> assets = DFreelandJson.GetArray(catalog, "assets");
            if (assets != null)
            {
                for (int i = 0; i < assets.Count; i++)
                {
                    var asset = assets[i] as Dictionary<string, object>;
                    if (asset == null) continue;
                    var cat = DFreelandJson.GetObject(asset, "category");
                    string cid = DFreelandJson.GetString(cat, "id");
                    if (cid.Length == 0) continue;
                    int current;
                    counts.TryGetValue(cid, out current);
                    counts[cid] = current + 1;
                    if (!derived.ContainsKey(cid))
                    {
                        var d = new Dictionary<string, object>();
                        d["id"] = cid;
                        d["ko"] = DFreelandJson.GetString(cat, "ko", cid);
                        d["en"] = DFreelandJson.GetString(cat, "en", cid);
                        d["count"] = 0;
                        derived[cid] = d;
                    }
                }
            }
            List<object> raw = DFreelandJson.GetArray(catalog, "categories");
            if (raw != null && raw.Count > 0)
            {
                for (int i = 0; i < raw.Count; i++)
                {
                    var item = raw[i] as Dictionary<string, object>;
                    if (item == null) continue;
                    var entry = new Dictionary<string, object>();
                    string cid = DFreelandJson.GetString(item, "id");
                    int c;
                    entry["id"] = cid;
                    entry["ko"] = DFreelandJson.GetString(item, "ko", cid);
                    entry["en"] = DFreelandJson.GetString(item, "en", cid);
                    entry["count"] = counts.TryGetValue(cid, out c) ? c : (int)DFreelandJson.GetLong(item, "count", 0);
                    output.Add(entry);
                }
                return output;
            }
            foreach (KeyValuePair<string, Dictionary<string, object>> kv in derived)
            {
                int c;
                counts.TryGetValue(kv.Key, out c);
                kv.Value["count"] = c;
                output.Add(kv.Value);
            }
            return output;
        }

        // ------------------------------------------------------------------
        //  Asset lookup / file selection
        // ------------------------------------------------------------------

        public static Dictionary<string, object> FindById(Dictionary<string, object> catalog, string assetId)
        {
            if (catalog == null || string.IsNullOrEmpty(assetId)) return null;
            List<object> assets = DFreelandJson.GetArray(catalog, "assets");
            if (assets == null) return null;
            for (int i = 0; i < assets.Count; i++)
            {
                var asset = assets[i] as Dictionary<string, object>;
                if (asset != null && DFreelandJson.GetString(asset, "id") == assetId) return asset;
            }
            return null;
        }

        /// <summary>
        /// GLB download candidate: GitHub Release original GLB (bytes + sha256 known),
        /// otherwise the site's web GLB (size only, SHA-256 recorded after the first download).
        /// </summary>
        public static Dictionary<string, object> PickGlb(Dictionary<string, object> asset)
        {
            if (asset == null) return null;
            string assetId = DFreelandJson.GetString(asset, "id", "model");
            var dl = DFreelandJson.GetObject(asset, "download");
            List<object> files = DFreelandJson.GetArray(dl, "github_files");
            if (files != null)
            {
                for (int i = 0; i < files.Count; i++)
                {
                    var f = files[i] as Dictionary<string, object>;
                    if (f == null) continue;
                    if (!string.Equals(DFreelandJson.GetString(f, "format"), "GLB", StringComparison.OrdinalIgnoreCase)) continue;
                    string url = DFreelandJson.GetString(f, "url");
                    if (url.Length == 0) continue;
                    var result = new Dictionary<string, object>();
                    result["url"] = url;
                    result["filename"] = DFreelandJson.GetString(f, "filename", assetId + ".glb");
                    result["bytes"] = DFreelandJson.GetLong(f, "bytes", 0);
                    result["sha256"] = DFreelandJson.GetString(f, "sha256").ToLowerInvariant();
                    result["source"] = "github_release";
                    return result;
                }
            }
            string web = DFreelandJson.GetString(dl, "web_glb_url").Trim();
            if (web.Length > 0)
            {
                var specs = DFreelandJson.GetObject(asset, "specs");
                var result = new Dictionary<string, object>();
                result["url"] = web;
                result["filename"] = assetId + ".glb";
                result["bytes"] = DFreelandJson.GetLong(specs, "web_glb_bytes", 0);
                result["sha256"] = "";
                result["source"] = "web_glb";
                return result;
            }
            return null;
        }

        private static Dictionary<string, object> PickReleaseFile(List<object> files, string format)
        {
            if (files == null) return null;
            for (int i = 0; i < files.Count; i++)
            {
                var f = files[i] as Dictionary<string, object>;
                if (f == null) continue;
                if (!string.Equals(DFreelandJson.GetString(f, "format"), format, StringComparison.OrdinalIgnoreCase)) continue;
                if (DFreelandJson.GetString(f, "url").Length == 0) continue;
                return f;
            }
            return null;
        }

        private static Dictionary<string, object> NormalizeFile(Dictionary<string, object> f)
        {
            if (f == null) return null;
            var result = new Dictionary<string, object>();
            result["url"] = DFreelandJson.GetString(f, "url");
            result["filename"] = DFreelandJson.GetString(f, "filename");
            result["bytes"] = DFreelandJson.GetLong(f, "bytes", 0);
            result["sha256"] = DFreelandJson.GetString(f, "sha256").ToLowerInvariant();
            result["format"] = DFreelandJson.GetString(f, "format");
            result["description"] = DFreelandJson.GetString(f, "description");
            return result;
        }

        /// <summary>
        /// OBJ fallback candidate (Unity's built-in ModelImporter reads OBJ + MTL without glTFast).
        /// Returns the OBJ file entry plus nested "mtl" and "textures" (TEXTURE_2K ZIP) entries.
        /// </summary>
        public static Dictionary<string, object> PickObj(Dictionary<string, object> asset)
        {
            if (asset == null) return null;
            string assetId = DFreelandJson.GetString(asset, "id", "model");
            var dl = DFreelandJson.GetObject(asset, "download");
            List<object> files = DFreelandJson.GetArray(dl, "github_files");
            if (files == null) return null;
            var obj = PickReleaseFile(files, "OBJ");
            if (obj == null) return null;
            var result = NormalizeFile(obj);
            result["filename"] = DFreelandJson.GetString(obj, "filename", assetId + ".obj");
            result["source"] = "github_release";
            result["mtl"] = NormalizeFile(PickReleaseFile(files, "MTL"));
            result["textures"] = NormalizeFile(PickReleaseFile(files, "TEXTURE_2K"));
            return result;
        }

        public static string PickPreviewUrl(Dictionary<string, object> asset)
        {
            var preview = DFreelandJson.GetObject(asset, "preview");
            string url = DFreelandJson.GetString(preview, "image_url");
            if (url.Length > 0) return url;
            return ThumbUrl(DFreelandJson.GetString(asset, "id"));
        }

        /// <summary>Flat dictionary describing everything the UI and importer need about an asset.</summary>
        public static Dictionary<string, object> AssetSummary(Dictionary<string, object> asset)
        {
            var s = new Dictionary<string, object>();
            if (asset == null) return s;

            var titles = DFreelandJson.GetObject(asset, "titles");
            var cat = DFreelandJson.GetObject(asset, "category");
            var specs = DFreelandJson.GetObject(asset, "specs");
            var lic = DFreelandJson.GetObject(asset, "license");
            var dims = DFreelandJson.GetObject(specs, "dimensions_m");
            var dl = DFreelandJson.GetObject(asset, "download");
            var desc = DFreelandJson.GetObject(asset, "descriptions");
            var formatsObj = DFreelandJson.GetObject(asset, "formats");
            var qualityObj = DFreelandJson.GetObject(asset, "quality");

            string assetId = DFreelandJson.GetString(asset, "id");
            string titleKo = DFreelandJson.GetString(titles, "ko");
            string titleEn = DFreelandJson.GetString(titles, "en");
            string categoryId = DFreelandJson.GetString(cat, "id");
            string categoryKo = DFreelandJson.GetString(cat, "ko", categoryId);
            string categoryEn = DFreelandJson.GetString(cat, "en", categoryId);

            var formats = new List<string>();
            List<object> list = DFreelandJson.GetArray(formatsObj, "list");
            if (list != null)
            {
                for (int i = 0; i < list.Count; i++) formats.Add(Convert.ToString(list[i], CultureInfo.InvariantCulture));
            }
            List<object> extras = DFreelandJson.GetArray(formatsObj, "extras");
            if (extras != null)
            {
                for (int i = 0; i < extras.Count; i++)
                {
                    string extra = Convert.ToString(extras[i], CultureInfo.InvariantCulture);
                    if (extra.Length > 0 && extra != "COMPLETE" && !formats.Contains(extra)) formats.Add(extra);
                }
            }

            string pageUrl = DFreelandJson.GetString(dl, "page_url");
            if (pageUrl.Length == 0) pageUrl = SiteUrl + "/model/" + assetId;

            var glb = PickGlb(asset);
            var obj = PickObj(asset);
            long quality = -1;
            if (qualityObj != null && qualityObj.ContainsKey("score")) quality = DFreelandJson.GetLong(qualityObj, "score", 0);

            s["id"] = assetId;
            s["title_ko"] = titleKo;
            s["title_en"] = titleEn;
            s["category_id"] = categoryId;
            s["category_ko"] = categoryKo;
            s["category_en"] = categoryEn;
            s["triangles"] = DFreelandJson.GetLong(specs, "triangles", 0);
            s["meshes"] = DFreelandJson.GetLong(specs, "meshes", DFreelandJson.GetLong(specs, "objects", 0));
            s["materials"] = DFreelandJson.GetLong(specs, "materials", 0);
            s["dim_x"] = DFreelandJson.GetDouble(dims, "x", 0.0);
            s["dim_y"] = DFreelandJson.GetDouble(dims, "y", 0.0);
            s["dim_z"] = DFreelandJson.GetDouble(dims, "z", 0.0);
            s["texture_resolution"] = DFreelandJson.GetString(specs, "texture_resolution", "-");
            s["texture_sets_count"] = DFreelandJson.GetLong(specs, "texture_sets_count", 0);
            s["formats"] = formats;
            s["license_id"] = DFreelandJson.GetString(lic, "id", "CC BY 4.0");
            s["license_url"] = DFreelandJson.GetString(lic, "url", LicenseUrl);
            s["license_attribution"] = DFreelandJson.GetString(lic, "attribution", "3DFreeland");
            s["author"] = DFreelandJson.GetString(asset, "author", Author);
            s["page_url"] = pageUrl;
            s["preview_url"] = PickPreviewUrl(asset);
            s["thumb_url"] = ThumbUrl(assetId);
            s["glb"] = glb;
            s["has_glb"] = glb != null;
            s["obj"] = obj;
            s["has_obj"] = obj != null;
            s["quality"] = quality;
            s["updated_at"] = DFreelandJson.GetString(asset, "updated_at");
            s["description_ko"] = DFreelandJson.GetString(desc, "ko");
            s["description_en"] = DFreelandJson.GetString(desc, "en");
            return s;
        }

        // ------------------------------------------------------------------
        //  Search
        // ------------------------------------------------------------------

        private sealed class Ranked
        {
            public Dictionary<string, object> asset;
            public int score;
            public long tri;
            public long quality;
            public string name;
            public string updated;
            public string id;
        }

        /// <summary>
        /// Search assets by keyword(s) (Korean or English, AND across tokens), category
        /// (id / Korean / English name) and sort mode.
        /// sortMode: relevance | triangles_asc | triangles_desc | name | quality | newest
        /// </summary>
        public static List<Dictionary<string, object>> Search(Dictionary<string, object> catalog, string query, string categoryId, string sortMode, int limit)
        {
            var output = new List<Dictionary<string, object>>();
            if (catalog == null) return output;
            List<object> assets = DFreelandJson.GetArray(catalog, "assets");
            if (assets == null) return output;

            string q = (query ?? "").Trim().ToLowerInvariant();
            var tokens = new List<string>();
            string[] parts = q.Split(new char[] { ' ', '\t', '\n', '\r' }, StringSplitOptions.RemoveEmptyEntries);
            for (int i = 0; i < parts.Length; i++)
            {
                string tk = parts[i].Trim(',', ' ');
                if (tk.Length > 0) tokens.Add(tk);
            }
            string catFilter = (categoryId ?? "").Trim().ToLowerInvariant();
            if (catFilter == "all" || catFilter == "전체" || catFilter == "*") catFilter = "";

            var ranked = new List<Ranked>(assets.Count);
            for (int i = 0; i < assets.Count; i++)
            {
                var a = assets[i] as Dictionary<string, object>;
                if (a == null) continue;
                var cat = DFreelandJson.GetObject(a, "category");
                if (catFilter.Length > 0)
                {
                    bool matched = false;
                    string[] keys = { "id", "ko", "en" };
                    for (int k = 0; k < keys.Length; k++)
                    {
                        if (DFreelandJson.GetString(cat, keys[k]).ToLowerInvariant() == catFilter)
                        {
                            matched = true;
                            break;
                        }
                    }
                    if (!matched) continue;
                }

                var specs = DFreelandJson.GetObject(a, "specs");
                long tri = DFreelandJson.GetLong(specs, "triangles", 0);
                var titles = DFreelandJson.GetObject(a, "titles");
                string ko = DFreelandJson.GetString(titles, "ko");
                string en = DFreelandJson.GetString(titles, "en");
                string id = DFreelandJson.GetString(a, "id");
                var desc = DFreelandJson.GetObject(a, "descriptions");
                string dko = DFreelandJson.GetString(desc, "ko");
                string den = DFreelandJson.GetString(desc, "en");
                List<object> tags = DFreelandJson.GetArray(a, "tags");

                string hayTitle = (ko + " " + en + " " + id).ToLowerInvariant();
                var tagsSb = new StringBuilder();
                if (tags != null)
                {
                    for (int t = 0; t < tags.Count; t++)
                    {
                        if (t > 0) tagsSb.Append(' ');
                        tagsSb.Append(Convert.ToString(tags[t], CultureInfo.InvariantCulture).ToLowerInvariant());
                    }
                }
                string hayTags = tagsSb.ToString();
                string hayCat = (DFreelandJson.GetString(cat, "id") + " " + DFreelandJson.GetString(cat, "ko") + " " + DFreelandJson.GetString(cat, "en")).ToLowerInvariant();
                string hayDesc = (dko + " " + den).ToLowerInvariant();

                int score = 0;
                if (tokens.Count > 0)
                {
                    bool ok = true;
                    for (int t = 0; t < tokens.Count; t++)
                    {
                        string ts = tokens[t];
                        if (hayTitle.IndexOf(ts, StringComparison.Ordinal) >= 0) score += 10;
                        else if (hayTags.IndexOf(ts, StringComparison.Ordinal) >= 0) score += 6;
                        else if (hayCat.IndexOf(ts, StringComparison.Ordinal) >= 0) score += 5;
                        else if (hayDesc.IndexOf(ts, StringComparison.Ordinal) >= 0) score += 2;
                        else
                        {
                            ok = false;
                            break;
                        }
                    }
                    if (!ok) continue;
                    if (hayTitle.IndexOf(q, StringComparison.Ordinal) >= 0) score += 8;
                    if (q == ko.ToLowerInvariant() || q == en.ToLowerInvariant()) score += 10;
                    if (tags != null)
                    {
                        for (int t = 0; t < tags.Count; t++)
                        {
                            if (Convert.ToString(tags[t], CultureInfo.InvariantCulture).ToLowerInvariant() == q)
                            {
                                score += 4;
                                break;
                            }
                        }
                    }
                }
                else
                {
                    score = 1;
                }

                var r = new Ranked();
                r.asset = a;
                r.score = score;
                r.tri = tri;
                r.quality = DFreelandJson.GetLong(DFreelandJson.GetObject(a, "quality"), "score", 0);
                r.name = ko.Length > 0 ? ko : en;
                r.updated = DFreelandJson.GetString(a, "updated_at");
                r.id = id;
                ranked.Add(r);
            }

            string mode = sortMode ?? "relevance";
            if (mode == "triangles_asc")
            {
                ranked.Sort(delegate(Ranked x, Ranked y)
                {
                    if (x.tri != y.tri) return x.tri < y.tri ? -1 : 1;
                    if (x.score != y.score) return x.score > y.score ? -1 : 1;
                    return string.CompareOrdinal(x.id, y.id);
                });
            }
            else if (mode == "triangles_desc")
            {
                ranked.Sort(delegate(Ranked x, Ranked y)
                {
                    if (x.tri != y.tri) return x.tri > y.tri ? -1 : 1;
                    if (x.score != y.score) return x.score > y.score ? -1 : 1;
                    return string.CompareOrdinal(x.id, y.id);
                });
            }
            else if (mode == "name")
            {
                ranked.Sort(delegate(Ranked x, Ranked y)
                {
                    int c = string.CompareOrdinal(x.name, y.name);
                    if (c != 0) return c;
                    return string.CompareOrdinal(x.id, y.id);
                });
            }
            else if (mode == "quality")
            {
                ranked.Sort(delegate(Ranked x, Ranked y)
                {
                    if (x.quality != y.quality) return x.quality > y.quality ? -1 : 1;
                    if (x.tri != y.tri) return x.tri > y.tri ? -1 : 1;
                    return string.CompareOrdinal(x.id, y.id);
                });
            }
            else if (mode == "newest")
            {
                ranked.Sort(delegate(Ranked x, Ranked y)
                {
                    int c = string.CompareOrdinal(y.updated, x.updated);
                    if (c != 0) return c;
                    if (x.score != y.score) return x.score > y.score ? -1 : 1;
                    return string.CompareOrdinal(x.id, y.id);
                });
            }
            else
            {
                ranked.Sort(delegate(Ranked x, Ranked y)
                {
                    if (x.score != y.score) return x.score > y.score ? -1 : 1;
                    if (x.quality != y.quality) return x.quality > y.quality ? -1 : 1;
                    if (x.tri != y.tri) return x.tri > y.tri ? -1 : 1;
                    return string.CompareOrdinal(x.id, y.id);
                });
            }

            int cap = (limit <= 0 || limit > ranked.Count) ? ranked.Count : limit;
            for (int i = 0; i < cap; i++) output.Add(ranked[i].asset);
            return output;
        }
    }
}
