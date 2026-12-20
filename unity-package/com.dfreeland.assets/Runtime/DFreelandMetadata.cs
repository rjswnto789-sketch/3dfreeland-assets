// 3DFreeland Free 3D Assets — Unity plugin runtime component (MIT License)
// https://github.com/rjswnto789-sketch/3dfreeland-assets
using UnityEngine;

namespace DFreeland.Assets
{
    /// <summary>
    /// Provenance and CC BY 4.0 attribution recorded on every asset placed by the
    /// 3DFreeland Asset Browser (<c>Window &gt; 3DFreeland &gt; Asset Browser</c>).
    /// Lives in the Runtime assembly so scenes that contain imported assets still build.
    /// </summary>
    [AddComponentMenu("3DFreeland/DFreeland Metadata")]
    [DisallowMultipleComponent]
    public class DFreelandMetadata : MonoBehaviour
    {
        [Header("3DFreeland Asset")]
        public string assetId;
        public string titleKo;
        public string titleEn;
        public string categoryId;
        public string categoryKo;

        [Header("Specs")]
        public int triangles;
        [Tooltip("가로(X) · 깊이(Y) · 높이(Z) 미터 — 3DFreeland 카탈로그 기준")]
        public Vector3 dimensionsMeters;
        public string textureResolution;

        [Header("License / Attribution")]
        public string licenseId = "CC BY 4.0";
        public string licenseUrl = "https://creativecommons.org/licenses/by/4.0/";
        public string author;
        public string attribution;
        public string sourceUrl;

        [Header("Import")]
        public string importFormat;
        public string assetPath;
        public string fileSha256;
        public int fileBytes;
        public string downloadSource;
        public string importedAt;
        public string addonVersion;
        public bool floorAligned;

        /// <summary>Ready-to-paste CC BY 4.0 credit line.</summary>
        public string GetAttributionText()
        {
            string title = !string.IsNullOrEmpty(titleKo) ? titleKo : titleEn;
            if (!string.IsNullOrEmpty(titleKo) && !string.IsNullOrEmpty(titleEn) && titleKo != titleEn)
            {
                title += " (" + titleEn + ")";
            }
            string who = string.IsNullOrEmpty(author) ? "최건주 (3DFreeland)" : author;
            string id = string.IsNullOrEmpty(licenseId) ? "CC BY 4.0" : licenseId;
            string url = string.IsNullOrEmpty(licenseUrl) ? "https://creativecommons.org/licenses/by/4.0/" : licenseUrl;
            string source = "3DFreeland" + (string.IsNullOrEmpty(sourceUrl) ? "" : " " + sourceUrl);
            return "\"" + title + "\" by " + who + " — " + id + " (" + url + "), source: " + source;
        }
    }
}
