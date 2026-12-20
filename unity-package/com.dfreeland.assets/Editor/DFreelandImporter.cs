// 3DFreeland Free 3D Assets — Unity Editor plugin (MIT License)
// https://github.com/rjswnto789-sketch/3dfreeland-assets
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using UnityEditor;
using UnityEditor.PackageManager;
using UnityEditor.PackageManager.Requests;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace DFreeland.Assets.Editor
{
    public enum DFreelandImportFormat
    {
        Auto = 0,
        Glb = 1,
        Obj = 2
    }

    public sealed class DFreelandImportProgress
    {
        public string stage = "";
        public string message = "";
        public float ratio = 0f;
    }

    public sealed class DFreelandImportResult
    {
        public bool ok = false;
        public bool saved = false;         // file stored under Assets/ but not placed in the scene
        public bool needsGltfast = false;
        public bool cancelled = false;
        public string error = "";
        public string message = "";
        public string assetId = "";
        public string format = "";
        public string assetPath = "";
        public string sha256 = "";
        public long bytes = 0;
        public string source = "";
        public GameObject placedObject = null;
    }

    /// <summary>
    /// One-click importer for the Unity Editor.
    ///
    /// GLB path : download (size + SHA-256 verified) → Assets/3DFreeland/&lt;id&gt;.glb →
    ///            AssetDatabase.Refresh() → glTFast importer → place in the active scene.
    /// OBJ path : fallback when glTFast is not installed — OBJ + MTL + 2K texture ZIP
    ///            → Assets/3DFreeland/&lt;id&gt;/ → built-in ModelImporter → place in the active scene.
    ///
    /// The placed object gets a <c>3DFreeland_&lt;id&gt;</c> holder aligned to the floor
    /// (lowest y = placement y, footprint centre = placement x/z) with a
    /// <see cref="DFreelandMetadata"/> component recording id, license, source and hashes.
    /// </summary>
    public static class DFreelandImporter
    {
        public const string GltfastPackageId = "com.unity.cloud.gltfast";
        private const int DownloadTimeoutSeconds = 180;

        private static DFreelandImportJob _job;
        private static bool _gltfastChecked;
        private static bool _gltfastInstalled;
        private static AddRequest _addRequest;
        private static Action<bool, string> _installDone;

        public static bool IsBusy { get { return _job != null; } }

        private sealed class DFreelandImportJob
        {
            public Dictionary<string, object> asset;
            public Dictionary<string, object> summary;
            public DFreelandImportFormat preferred;
            public bool alignFloor = true;
            public bool centerXZ = true;
            public Vector3 placement = Vector3.zero;
            public Action<DFreelandImportProgress> onProgress;
            public Action<DFreelandImportResult> onDone;
            public string id = "";
            public string title = "";
            public string format = "";
            public string sha256 = "";
            public long bytes = 0;
            public string source = "";
            public bool cancelled = false;
            public bool finished = false;
            public string currentTemp = "";
            public DFreelandWebRequest activeRequest = null;

            public void Report(string stage, string message, float ratio)
            {
                if (onProgress == null) return;
                var p = new DFreelandImportProgress();
                p.stage = stage;
                p.message = message;
                p.ratio = ratio;
                try { onProgress(p); } catch (Exception ex) { Debug.LogError("[3DFreeland] 진행 콜백 오류: " + ex); }
            }

            public void Finish(DFreelandImportResult result)
            {
                if (finished) return;
                finished = true;
                result.assetId = id;
                result.format = format;
                if (string.IsNullOrEmpty(result.sha256)) result.sha256 = sha256;
                if (result.bytes == 0) result.bytes = bytes;
                if (string.IsNullOrEmpty(result.source)) result.source = source;
                if (ReferenceEquals(_job, this)) _job = null;
                if (activeRequest != null)
                {
                    activeRequest.Cancel();
                    activeRequest = null;
                }
                CleanupTemp();
                if (onDone != null)
                {
                    try { onDone(result); } catch (Exception ex) { Debug.LogError("[3DFreeland] 완료 콜백 오류: " + ex); }
                }
            }

            public void CleanupTemp()
            {
                if (!string.IsNullOrEmpty(currentTemp) && File.Exists(currentTemp))
                {
                    try { File.Delete(currentTemp); } catch { /* ignore */ }
                }
                currentTemp = "";
            }
        }

        private static DFreelandImportResult Failure(string message)
        {
            var r = new DFreelandImportResult();
            r.ok = false;
            r.error = message ?? "";
            r.message = message ?? "";
            return r;
        }

        private static string Shorten(string sha)
        {
            if (string.IsNullOrEmpty(sha)) return "";
            return sha.Length > 12 ? sha.Substring(0, 12) + "…" : sha;
        }

        // ------------------------------------------------------------------
        //  glTFast detection / installation
        // ------------------------------------------------------------------

        /// <summary>
        /// glTFast registers the .glb/.gltf ScriptedImporter. Detected by reflection so the
        /// plugin has no hard package dependency and still works through the OBJ fallback.
        /// </summary>
        public static bool IsGltfastInstalled(bool forceRecheck = false)
        {
            if (_gltfastChecked && !forceRecheck) return _gltfastInstalled;
            _gltfastChecked = true;
            bool found = false;
            try
            {
                System.Reflection.Assembly[] assemblies = AppDomain.CurrentDomain.GetAssemblies();
                for (int i = 0; i < assemblies.Length && !found; i++)
                {
                    System.Reflection.Assembly asm = assemblies[i];
                    string name;
                    try { name = asm.GetName().Name ?? ""; } catch { continue; }
                    if (name.IndexOf("gltf", StringComparison.OrdinalIgnoreCase) < 0) continue;
                    try
                    {
                        if (asm.GetType("GLTFast.GltfImport", false) != null) found = true;
                        else if (asm.GetType("GLTFast.GltfAsset", false) != null) found = true;
                    }
                    catch { /* ignore this assembly */ }
                }
                if (!found && Type.GetType("GLTFast.GltfImport, glTFast", false) != null) found = true;
            }
            catch
            {
                found = false;
            }
            _gltfastInstalled = found;
            return found;
        }

        public static bool IsInstallingGltfast { get { return _addRequest != null; } }

        /// <summary>Adds com.unity.cloud.gltfast through the Package Manager and polls until done.</summary>
        public static void InstallGltfast(Action<bool, string> onDone)
        {
            if (_addRequest != null)
            {
                if (onDone != null) onDone(false, "이미 설치 요청이 진행 중입니다.");
                return;
            }
            try
            {
                _installDone = onDone;
                _addRequest = Client.Add(GltfastPackageId);
                EditorApplication.update += PollGltfastInstall;
            }
            catch (Exception ex)
            {
                _installDone = null;
                if (onDone != null) onDone(false, ex.Message);
            }
        }

        private static void PollGltfastInstall()
        {
            if (_addRequest == null)
            {
                EditorApplication.update -= PollGltfastInstall;
                return;
            }
            if (!_addRequest.IsCompleted) return;
            EditorApplication.update -= PollGltfastInstall;
            AddRequest req = _addRequest;
            _addRequest = null;
            Action<bool, string> cb = _installDone;
            _installDone = null;
            bool ok = req.Status == StatusCode.Success;
            string error = "";
            if (!ok)
            {
                if (req.Error != null && !string.IsNullOrEmpty(req.Error.message)) error = req.Error.message;
                else error = "Package Manager 오류 (" + req.Status + ")";
            }
            IsGltfastInstalled(true);
            if (cb != null) cb(ok, error);
        }

        // ------------------------------------------------------------------
        //  Format resolution
        // ------------------------------------------------------------------

        /// <summary>
        /// Which format the importer will use: "GLB", "OBJ" or "" (nothing available).
        /// Auto prefers GLB when glTFast is installed, otherwise OBJ, otherwise GLB (needs glTFast).
        /// </summary>
        public static string ResolveFormat(Dictionary<string, object> summary, DFreelandImportFormat preferred, bool gltfastInstalled)
        {
            if (summary == null) return "";
            bool hasGlb = DFreelandJson.GetBool(summary, "has_glb", false);
            bool hasObj = DFreelandJson.GetBool(summary, "has_obj", false);
            if (preferred == DFreelandImportFormat.Glb) return hasGlb ? "GLB" : (hasObj ? "OBJ" : "");
            if (preferred == DFreelandImportFormat.Obj) return hasObj ? "OBJ" : (hasGlb ? "GLB" : "");
            if (hasGlb && gltfastInstalled) return "GLB";
            if (hasObj) return "OBJ";
            if (hasGlb) return "GLB";
            return "";
        }

        // ------------------------------------------------------------------
        //  Import entry points
        // ------------------------------------------------------------------

        public static void Import(Dictionary<string, object> asset, Dictionary<string, object> summary, DFreelandImportFormat preferred,
            bool alignFloor, bool centerXZ, Vector3 placement,
            Action<DFreelandImportProgress> onProgress, Action<DFreelandImportResult> onDone)
        {
            if (_job != null)
            {
                if (onDone != null) onDone(Failure("다른 에셋을 임포트하는 중입니다. 끝난 뒤 다시 시도하세요."));
                return;
            }
            if (summary == null || DFreelandJson.GetString(summary, "id").Length == 0)
            {
                if (onDone != null) onDone(Failure("선택한 에셋 정보가 없습니다."));
                return;
            }
            Scene scene = SceneManager.GetActiveScene();
            if (!scene.IsValid() || !scene.isLoaded)
            {
                if (onDone != null) onDone(Failure("열려 있는 씬이 없습니다. 새 씬을 만들거나 씬을 연 뒤 임포트하세요."));
                return;
            }
            string format = ResolveFormat(summary, preferred, IsGltfastInstalled());
            if (format.Length == 0)
            {
                if (onDone != null) onDone(Failure("이 에셋에는 지원되는 GLB/OBJ 파일이 없습니다."));
                return;
            }

            var job = new DFreelandImportJob();
            job.asset = asset;
            job.summary = summary;
            job.preferred = preferred;
            job.alignFloor = alignFloor;
            job.centerXZ = centerXZ;
            job.placement = placement;
            job.onProgress = onProgress;
            job.onDone = onDone;
            job.id = DFreelandJson.GetString(summary, "id");
            job.format = format;
            string ko = DFreelandJson.GetString(summary, "title_ko");
            job.title = ko.Length > 0 ? ko : DFreelandJson.GetString(summary, "title_en", job.id);
            _job = job;
            job.Report("start", "준비 중: " + job.title, 0.02f);
            try
            {
                if (format == "GLB") ImportGlb(job);
                else ImportObj(job);
            }
            catch (Exception ex)
            {
                job.Finish(Failure("임포트 중 오류: " + ex.Message));
            }
        }

        public static void CancelCurrent()
        {
            DFreelandImportJob job = _job;
            if (job == null) return;
            job.cancelled = true;
            if (job.activeRequest != null)
            {
                job.activeRequest.Cancel();
                job.activeRequest = null;
            }
            DFreelandImportResult r = Failure("사용자가 임포트를 취소했습니다.");
            r.cancelled = true;
            job.Finish(r);
        }

        // ------------------------------------------------------------------
        //  GLB path
        // ------------------------------------------------------------------

        private static void ImportGlb(DFreelandImportJob job)
        {
            Dictionary<string, object> glb = DFreelandJson.GetObject(job.summary, "glb");
            if (glb == null)
            {
                job.Finish(Failure("GLB 다운로드 정보가 없습니다."));
                return;
            }
            string dest = DFreelandApiClient.ImportDir + "/" + DFreelandApiClient.SafeFileName(job.id) + ".glb";
            try { Directory.CreateDirectory(DFreelandApiClient.ImportDir); } catch { /* ignore */ }

            DownloadVerified(job, glb, dest, 0.05f, 0.55f, delegate(bool ok, string error)
            {
                if (!ok)
                {
                    DFreelandImportResult r = Failure(error);
                    r.cancelled = job.cancelled;
                    job.Finish(r);
                    return;
                }
                if (!IsGltfastInstalled())
                {
                    DFreelandImportResult r = Failure("GLB를 " + dest + " 에 저장했습니다. Unity 기본 임포터는 GLB를 읽지 못하므로 glTFast(" + GltfastPackageId + ")를 설치한 뒤 다시 임포트하세요.");
                    r.saved = true;
                    r.needsGltfast = true;
                    r.assetPath = dest;
                    job.Finish(r);
                    return;
                }
                job.Report("import", "Unity 임포트 중: " + Path.GetFileName(dest) + " (glTFast)", 0.68f);
                try
                {
                    AssetDatabase.ImportAsset(dest, ImportAssetOptions.ForceUpdate);
                    AssetDatabase.Refresh();
                }
                catch (Exception ex)
                {
                    job.Finish(Failure("AssetDatabase 임포트 실패: " + ex.Message));
                    return;
                }
                WaitForModelAsset(job, dest, 90.0, delegate(GameObject model, string waitError)
                {
                    if (model == null)
                    {
                        job.Finish(Failure(waitError));
                        return;
                    }
                    PlaceInScene(job, model, dest);
                });
            });
        }

        // ------------------------------------------------------------------
        //  OBJ fallback path
        // ------------------------------------------------------------------

        private static void ImportObj(DFreelandImportJob job)
        {
            Dictionary<string, object> obj = DFreelandJson.GetObject(job.summary, "obj");
            if (obj == null)
            {
                job.Finish(Failure("OBJ 다운로드 정보가 없습니다."));
                return;
            }
            string folder = DFreelandApiClient.ImportDir + "/" + DFreelandApiClient.SafeFileName(job.id);
            try { Directory.CreateDirectory(folder); } catch { /* ignore */ }
            string objName = DFreelandJson.GetString(obj, "filename", job.id + ".obj");
            string objPath = folder + "/" + objName;

            DownloadVerified(job, obj, objPath, 0.05f, 0.30f, delegate(bool ok, string error)
            {
                if (!ok)
                {
                    DFreelandImportResult r = Failure(error);
                    r.cancelled = job.cancelled;
                    job.Finish(r);
                    return;
                }
                DownloadMtlThenTextures(job, obj, folder, objPath);
            });
        }

        private static void DownloadMtlThenTextures(DFreelandImportJob job, Dictionary<string, object> obj, string folder, string objPath)
        {
            Dictionary<string, object> mtl = DFreelandJson.GetObject(obj, "mtl");
            if (mtl == null)
            {
                DownloadTexturesThenImport(job, obj, folder, objPath);
                return;
            }
            string mtlName = DFreelandJson.GetString(mtl, "filename", job.id + ".mtl");
            string mtlPath = folder + "/" + mtlName;
            DownloadVerified(job, mtl, mtlPath, 0.35f, 0.05f, delegate(bool ok, string error)
            {
                if (!ok)
                {
                    DFreelandImportResult r = Failure(error);
                    r.cancelled = job.cancelled;
                    job.Finish(r);
                    return;
                }
                DownloadTexturesThenImport(job, obj, folder, objPath);
            });
        }

        private static void DownloadTexturesThenImport(DFreelandImportJob job, Dictionary<string, object> obj, string folder, string objPath)
        {
            Dictionary<string, object> textures = DFreelandJson.GetObject(obj, "textures");
            if (textures == null)
            {
                FinishObjImport(job, objPath);
                return;
            }
            string zipPath = DFreelandApiClient.DownloadsDir + "/" + DFreelandApiClient.SafeFileName(job.id) + "_textures.zip";
            DownloadVerified(job, textures, zipPath, 0.40f, 0.25f, delegate(bool ok, string error)
            {
                if (!ok)
                {
                    DFreelandImportResult r = Failure(error);
                    r.cancelled = job.cancelled;
                    job.Finish(r);
                    return;
                }
                job.Report("extract", "텍스처 압축 해제 중…", 0.68f);
                try
                {
                    ExtractImages(zipPath, folder);
                }
                catch (Exception ex)
                {
                    SafeDelete(zipPath);
                    job.Finish(Failure("텍스처 압축 해제 실패: " + ex.Message));
                    return;
                }
                SafeDelete(zipPath);
                FinishObjImport(job, objPath);
            });
        }

        private static void FinishObjImport(DFreelandImportJob job, string objPath)
        {
            job.Report("import", "Unity 임포트 중: " + Path.GetFileName(objPath), 0.72f);
            try
            {
                AssetDatabase.ImportAsset(objPath, ImportAssetOptions.ForceUpdate);
                AssetDatabase.Refresh();
            }
            catch (Exception ex)
            {
                job.Finish(Failure("AssetDatabase 임포트 실패: " + ex.Message));
                return;
            }
            WaitForModelAsset(job, objPath, 90.0, delegate(GameObject model, string waitError)
            {
                if (model == null)
                {
                    job.Finish(Failure(waitError));
                    return;
                }
                PlaceInScene(job, model, objPath);
            });
        }

        /// <summary>Extracts only image entries (jpg/jpeg/png) from the 2K texture ZIP into the model folder.</summary>
        internal static int ExtractImages(string zipPath, string folder)
        {
            int count = 0;
            Directory.CreateDirectory(folder);
            using (ZipArchive archive = ZipFile.OpenRead(zipPath))
            {
                foreach (ZipArchiveEntry entry in archive.Entries)
                {
                    string name = entry.Name;
                    if (string.IsNullOrEmpty(name)) continue;
                    string ext = Path.GetExtension(name).ToLowerInvariant();
                    if (ext != ".jpg" && ext != ".jpeg" && ext != ".png") continue;
                    string dest = Path.Combine(folder, name);
                    entry.ExtractToFile(dest, true);
                    count++;
                }
            }
            return count;
        }

        // ------------------------------------------------------------------
        //  Download + verification
        // ------------------------------------------------------------------

        /// <summary>
        /// Downloads <paramref name="entry"/> to <paramref name="destPath"/> and verifies the byte size and
        /// SHA-256 against the catalog (web GLBs without a catalog hash are compared with the hash recorded
        /// on the first download, then recorded). An already-present valid file is reused without downloading.
        /// </summary>
        private static void DownloadVerified(DFreelandImportJob job, Dictionary<string, object> entry, string destPath,
            float progressBase, float progressSpan, Action<bool, string> done)
        {
            if (job.cancelled)
            {
                done(false, "사용자가 임포트를 취소했습니다.");
                return;
            }
            string url = DFreelandJson.GetString(entry, "url");
            string filename = DFreelandJson.GetString(entry, "filename", Path.GetFileName(destPath));
            long expectedBytes = DFreelandJson.GetLong(entry, "bytes", 0);
            string expectedSha = DFreelandJson.GetString(entry, "sha256").ToLowerInvariant();
            string source = DFreelandJson.GetString(entry, "source", "github_release");
            if (url.Length == 0)
            {
                done(false, "다운로드 주소가 없습니다: " + filename);
                return;
            }

            string existingError;
            if (File.Exists(destPath) && ValidateFile(destPath, expectedBytes, expectedSha, source, job.id, out existingError))
            {
                long existingSize = 0;
                try { existingSize = new FileInfo(destPath).Length; } catch { /* ignore */ }
                job.bytes = existingSize;
                job.sha256 = expectedSha.Length > 0 ? expectedSha : DFreelandApiClient.Sha256HexFile(destPath);
                job.source = source;
                job.Report("verify", "이미 받아 둔 파일 검증 통과: " + filename, progressBase + progressSpan);
                done(true, "");
                return;
            }

            string dir = DFreelandApiClient.DownloadsDir;
            Directory.CreateDirectory(dir);
            string tempPath = dir + "/" + DFreelandApiClient.SafeFileName(job.id) + "_" + DFreelandApiClient.SafeFileName(filename) + ".part";
            job.currentTemp = tempPath;
            string sizeText = expectedBytes > 0 ? " (" + DFreelandApiClient.FormatBytes(expectedBytes) + ")" : "";
            job.Report("download", "다운로드 중: " + filename + sizeText, progressBase);

            job.activeRequest = DFreelandWebRequest.GetFile(url, tempPath, DownloadTimeoutSeconds,
                delegate(float p)
                {
                    job.Report("download", "다운로드 중: " + filename + " " + (p * 100f).ToString("0", CultureInfo.InvariantCulture) + "%", progressBase + progressSpan * 0.85f * p);
                },
                delegate(bool ok, long size, string error)
                {
                    job.activeRequest = null;
                    if (job.cancelled)
                    {
                        done(false, "사용자가 임포트를 취소했습니다.");
                        return;
                    }
                    if (!ok)
                    {
                        SafeDelete(tempPath);
                        job.currentTemp = "";
                        done(false, "다운로드 실패: " + filename + " — " + error);
                        return;
                    }
                    string verifyError;
                    if (!ValidateFile(tempPath, expectedBytes, expectedSha, source, job.id, out verifyError))
                    {
                        SafeDelete(tempPath);
                        job.currentTemp = "";
                        done(false, verifyError);
                        return;
                    }
                    long actualSize = 0;
                    try { actualSize = new FileInfo(tempPath).Length; } catch { /* ignore */ }
                    string actualSha = expectedSha.Length > 0 ? expectedSha : DFreelandApiClient.Sha256HexFile(tempPath);
                    job.bytes = actualSize;
                    job.sha256 = actualSha;
                    job.source = source;
                    try
                    {
                        string parent = Path.GetDirectoryName(destPath);
                        if (!string.IsNullOrEmpty(parent)) Directory.CreateDirectory(parent);
                        MoveFile(tempPath, destPath);
                    }
                    catch (Exception ex)
                    {
                        SafeDelete(tempPath);
                        job.currentTemp = "";
                        done(false, "파일 저장 실패: " + filename + " — " + ex.Message);
                        return;
                    }
                    job.currentTemp = "";
                    if (expectedSha.Length == 0 && source == "web_glb")
                    {
                        DFreelandApiClient.SaveVerifyRecord(job.id, source, url, actualSize, actualSha);
                    }
                    job.Report("verify", "검증 완료: " + filename + " · SHA-256 " + Shorten(actualSha), progressBase + progressSpan);
                    done(true, "");
                });
        }

        private static void MoveFile(string source, string dest)
        {
            if (File.Exists(dest)) File.Delete(dest);
            try
            {
                File.Move(source, dest);
            }
            catch (IOException)
            {
                File.Copy(source, dest, true);
                File.Delete(source);
            }
        }

        private static void SafeDelete(string path)
        {
            try
            {
                if (!string.IsNullOrEmpty(path) && File.Exists(path)) File.Delete(path);
            }
            catch { /* ignore */ }
        }

        /// <summary>
        /// Size + SHA-256 verification against the catalog entry.
        /// With no catalog hash (site web GLB) the hash recorded on the first download is enforced.
        /// </summary>
        internal static bool ValidateFile(string path, long expectedBytes, string expectedSha, string source, string assetId, out string error)
        {
            error = "";
            long actualBytes = 0;
            try
            {
                actualBytes = new FileInfo(path).Length;
            }
            catch (Exception ex)
            {
                error = "파일을 읽을 수 없습니다: " + ex.Message;
                return false;
            }
            if (actualBytes == 0)
            {
                error = "빈 파일입니다: " + Path.GetFileName(path);
                return false;
            }
            if (expectedBytes > 0 && actualBytes != expectedBytes)
            {
                error = "파일 크기가 카탈로그와 다릅니다 (예상 " + expectedBytes + " B, 실제 " + actualBytes + " B): " + Path.GetFileName(path);
                return false;
            }
            string actualSha = DFreelandApiClient.Sha256HexFile(path);
            if (expectedSha.Length > 0)
            {
                if (!string.Equals(actualSha, expectedSha, StringComparison.OrdinalIgnoreCase))
                {
                    error = "SHA-256 불일치 — 파일이 손상되었거나 변경되었습니다: " + Path.GetFileName(path) + " (기대 " + Shorten(expectedSha) + ", 실제 " + Shorten(actualSha) + ")";
                    return false;
                }
                return true;
            }
            if (source == "web_glb")
            {
                string recorded = DFreelandApiClient.ReadRecordedHash(assetId);
                if (recorded.Length > 0 && !string.Equals(recorded, actualSha, StringComparison.OrdinalIgnoreCase))
                {
                    error = "이전에 기록한 SHA-256과 다릅니다: " + Path.GetFileName(path) + " (기록 " + Shorten(recorded) + ", 실제 " + Shorten(actualSha) + ")";
                    return false;
                }
            }
            return true;
        }

        // ------------------------------------------------------------------
        //  Unity import wait + scene placement
        // ------------------------------------------------------------------

        private static void WaitForModelAsset(DFreelandImportJob job, string assetPath, double timeoutSeconds, Action<GameObject, string> done)
        {
            DateTime deadline = DateTime.UtcNow.AddSeconds(timeoutSeconds);
            EditorApplication.CallbackFunction tick = null;
            tick = delegate
            {
                if (job.cancelled)
                {
                    EditorApplication.update -= tick;
                    done(null, "사용자가 임포트를 취소했습니다.");
                    return;
                }
                if (EditorApplication.isCompiling || EditorApplication.isUpdating) return;
                if (DateTime.UtcNow > deadline)
                {
                    EditorApplication.update -= tick;
                    string hint = job.format == "GLB"
                        ? "GLB 임포트 대기 시간 초과: " + assetPath + " — glTFast 설치·Console 오류를 확인하거나 OBJ 폴백을 사용하세요."
                        : "모델 임포트 대기 시간 초과: " + assetPath + " — Console의 임포트 오류를 확인하세요.";
                    done(null, hint);
                    return;
                }
                GameObject loaded = AssetDatabase.LoadAssetAtPath<GameObject>(assetPath);
                if (loaded != null)
                {
                    EditorApplication.update -= tick;
                    done(loaded, null);
                }
            };
            EditorApplication.update += tick;
        }

        private static bool TryComputeBounds(GameObject instance, out Bounds bounds)
        {
            bounds = new Bounds(Vector3.zero, Vector3.zero);
            Renderer[] renderers = instance.GetComponentsInChildren<Renderer>(true);
            bool has = false;
            for (int i = 0; i < renderers.Length; i++)
            {
                Renderer r = renderers[i];
                if (r == null) continue;
                if (!has)
                {
                    bounds = r.bounds;
                    has = true;
                }
                else
                {
                    bounds.Encapsulate(r.bounds);
                }
            }
            return has;
        }

        private static void PlaceInScene(DFreelandImportJob job, GameObject modelAsset, string assetPath)
        {
            Scene scene = SceneManager.GetActiveScene();
            if (!scene.IsValid() || !scene.isLoaded)
            {
                job.Finish(Failure("열려 있는 씬이 없습니다."));
                return;
            }
            job.Report("scene", "씬에 배치 중…", 0.88f);

            GameObject instance = null;
            try { instance = PrefabUtility.InstantiatePrefab(modelAsset) as GameObject; }
            catch { instance = null; }
            if (instance == null)
            {
                try { instance = UnityEngine.Object.Instantiate(modelAsset); }
                catch { instance = null; }
            }
            if (instance == null)
            {
                job.Finish(Failure("모델 인스턴스를 만들지 못했습니다: " + assetPath));
                return;
            }

            var holder = new GameObject("3DFreeland_" + DFreelandApiClient.SafeFileName(job.id));
            holder.transform.position = job.placement;
            instance.transform.SetParent(holder.transform, false);
            instance.transform.localPosition = Vector3.zero;

            Vector3 origin = holder.transform.position;
            Bounds bounds;
            if (TryComputeBounds(instance, out bounds))
            {
                Vector3 shift = Vector3.zero;
                if (job.alignFloor) shift.y = bounds.min.y - origin.y;
                if (job.centerXZ)
                {
                    shift.x = bounds.center.x - origin.x;
                    shift.z = bounds.center.z - origin.z;
                }
                if (shift.x != 0f || shift.y != 0f || shift.z != 0f)
                {
                    instance.transform.position = instance.transform.position - shift;
                }
            }

            DFreelandMetadata meta = holder.AddComponent<DFreelandMetadata>();
            meta.assetId = job.id;
            meta.titleKo = DFreelandJson.GetString(job.summary, "title_ko");
            meta.titleEn = DFreelandJson.GetString(job.summary, "title_en");
            meta.categoryId = DFreelandJson.GetString(job.summary, "category_id");
            meta.categoryKo = DFreelandJson.GetString(job.summary, "category_ko");
            meta.triangles = (int)DFreelandJson.GetLong(job.summary, "triangles", 0);
            meta.dimensionsMeters = new Vector3(
                (float)DFreelandJson.GetDouble(job.summary, "dim_x", 0.0),
                (float)DFreelandJson.GetDouble(job.summary, "dim_y", 0.0),
                (float)DFreelandJson.GetDouble(job.summary, "dim_z", 0.0));
            meta.textureResolution = DFreelandJson.GetString(job.summary, "texture_resolution", "-");
            meta.licenseId = DFreelandJson.GetString(job.summary, "license_id", "CC BY 4.0");
            meta.licenseUrl = DFreelandJson.GetString(job.summary, "license_url", DFreelandApiClient.LicenseUrl);
            meta.author = DFreelandJson.GetString(job.summary, "author", DFreelandApiClient.Author);
            meta.attribution = DFreelandApiClient.Attribution;
            meta.sourceUrl = DFreelandJson.GetString(job.summary, "page_url");
            meta.importFormat = job.format;
            meta.assetPath = assetPath;
            meta.fileSha256 = job.sha256;
            meta.fileBytes = job.bytes > int.MaxValue ? int.MaxValue : (int)job.bytes;
            meta.downloadSource = job.source;
            meta.importedAt = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture);
            meta.addonVersion = DFreelandApiClient.AddonVersion;
            meta.floorAligned = job.alignFloor;

            Undo.RegisterCreatedObjectUndo(holder, "3DFreeland Import " + job.id);
            EditorSceneManager.MarkSceneDirty(scene);
            Selection.activeGameObject = holder;
            EditorGUIUtility.PingObject(holder);

            var result = new DFreelandImportResult();
            result.ok = true;
            result.assetPath = assetPath;
            result.placedObject = holder;
            string align = (job.alignFloor ? " · 바닥 y=0 정렬" : "") + (job.centerXZ ? " · 중심 x/z=0" : "");
            result.message = job.title + " — " + job.format + " 임포트 완료 · "
                + DFreelandApiClient.FormatNumber(DFreelandJson.GetLong(job.summary, "triangles", 0)) + " tris" + align
                + " · " + assetPath
                + (job.sha256.Length > 0 ? " · SHA-256 " + Shorten(job.sha256) : "");
            job.Report("done", result.message, 1f);
            job.Finish(result);
        }
    }
}
