// Type-check + pure-logic test harness for the 3DFreeland Unity Editor plugin.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using DFreeland.Assets;
using DFreeland.Assets.Editor;

internal static class Program
{
    private static int _passed;
    private static readonly List<string> _failures = new List<string>();

    private static void Check(bool cond, string name, string detail = "")
    {
        if (cond)
        {
            _passed++;
            Console.WriteLine("PASS  " + name + (detail.Length > 0 ? "  [" + detail + "]" : ""));
        }
        else
        {
            _failures.Add(name + (detail.Length > 0 ? " (" + detail + ")" : ""));
            Console.WriteLine("FAIL  " + name + (detail.Length > 0 ? "  [" + detail + "]" : ""));
        }
    }

    private static int Main(string[] args)
    {
        Console.OutputEncoding = Encoding.UTF8;
        string repo = args.Length > 0 ? args[0] : ".";
        string mtlPath = args.Length > 1 ? args[1] : "";
        string texZip = args.Length > 2 ? args[2] : "";
        string catalogPath = Path.Combine(repo, "api", "v1", "assets.json");

        // ---------- 1. JSON parser --------------------------------
        object jv; string jerr;
        Check(DFreelandJson.TryParse("{\"a\":1,\"b\":[true,null,\"x\\u0041\\n\"],\"c\":-2.5e2}", out jv, out jerr), "json: basic parse", jerr);
        var jo = jv as Dictionary<string, object>;
        Check(jo != null && DFreelandJson.GetLong(jo, "a") == 1, "json: int value");
        var jb = DFreelandJson.GetArray(jo, "b");
        Check(jb != null && jb.Count == 3 && (bool)jb[0] == true && jb[1] == null && (string)jb[2] == "xA\n", "json: array/bool/null/escape");
        Check(Math.Abs(DFreelandJson.GetDouble(jo, "c") + 250.0) < 1e-9, "json: exponent number");
        object bad; string badErr;
        Check(!DFreelandJson.TryParse("{broken", out bad, out badErr) && badErr.Length > 0, "json: rejects broken", badErr);
        Check(!DFreelandJson.TryParse("[1,2", out bad, out badErr), "json: rejects unterminated array");
        Check(!DFreelandJson.TryParse("{\"a\":1} trailing", out bad, out badErr), "json: rejects trailing garbage");
        Check(!DFreelandJson.TryParse("", out bad, out badErr), "json: rejects empty");
        Check(!DFreelandApiClient.TryParseCatalog("{}", out _), "catalog: rejects object without assets");
        Check(!DFreelandApiClient.TryParseCatalog("{\"assets\": 3}", out _), "catalog: rejects non-array assets");
        string round = DFreelandJson.Stringify(new Dictionary<string, object> { { "k", "한글 \"quote\"\n" }, { "n", 3.0 }, { "arr", new List<object> { 1.0, true } } });
        Check(round == "{\"k\":\"한글 \\\"quote\\\"\\n\",\"n\":3,\"arr\":[1,true]}", "json: stringify", round);

        // ---------- 2. real catalog -------------------------------
        var sw = Stopwatch.StartNew();
        string text = File.ReadAllText(catalogPath, Encoding.UTF8);
        Dictionary<string, object> catalog;
        Check(DFreelandApiClient.TryParseCatalog(text, out catalog), "catalog: real api/v1/assets.json parses", "bytes=" + text.Length);
        sw.Stop();
        long parseMs = sw.ElapsedMilliseconds;
        List<object> assets = DFreelandJson.GetArray(catalog, "assets");
        Check(assets != null && assets.Count == 274, "catalog: 274 assets", "count=" + (assets != null ? assets.Count : -1) + ", parse=" + parseMs + "ms");
        Console.WriteLine("      parse time: " + parseMs + " ms");

        var cats = DFreelandApiClient.CategoriesOf(catalog);
        int catSum = 0; foreach (var c in cats) catSum += (int)DFreelandJson.GetLong(c, "count", 0);
        Check(cats.Count == 8 && catSum == assets.Count, "catalog: 8 categories, counts sum to total", "cats=" + cats.Count + ", sum=" + catSum);
        var furniture = cats.FirstOrDefault(c => DFreelandJson.GetString(c, "id") == "furniture");
        Check(furniture != null && (int)DFreelandJson.GetLong(furniture, "count") == 37 && DFreelandJson.GetString(furniture, "ko") == "가구", "catalog: furniture=가구 37");

        // ---------- 3. search -------------------------------------
        var q1 = DFreelandApiClient.Search(catalog, "소파", "", "relevance", 200);
        var q2 = DFreelandApiClient.Search(catalog, "sofa", "", "relevance", 200);
        var q3 = DFreelandApiClient.Search(catalog, "CNC", "", "relevance", 200);
        Console.WriteLine("      검색: 소파=" + q1.Count + ", sofa=" + q2.Count + ", CNC=" + q3.Count);
        Check(q1.Count == 4, "search: '소파' = 4", q1.Count.ToString());
        Check(q2.Count == 3, "search: 'sofa' = 3", q2.Count.ToString());
        Check(q3.Count == 4, "search: 'CNC' = 4", q3.Count.ToString());
        Check(DFreelandJson.GetString(DFreelandJson.GetObject(q1[0], "titles"), "ko").Contains("소파") && DFreelandJson.GetString(DFreelandJson.GetObject(q2[0], "titles"), "en").Contains("Sofa"), "search: best matches ranked first", DFreelandJson.GetString(q1[0], "id"));
        var all = DFreelandApiClient.Search(catalog, "", "", "relevance", 0);
        Check(all.Count == 274, "search: empty query returns all", all.Count.ToString());
        var multi = DFreelandApiClient.Search(catalog, "원목 와인", "", "relevance", 200);
        Check(multi.Count > 0, "search: multi-token AND finds results", multi.Count.ToString());
        var catF = DFreelandApiClient.Search(catalog, "", "furniture", "relevance", 0);
        var catK = DFreelandApiClient.Search(catalog, "", "가구", "relevance", 0);
        Check(catF.Count == 37 && catK.Count == 37, "search: category filter id/ko = 37", catF.Count + "/" + catK.Count);
        var asc = DFreelandApiClient.Search(catalog, "", "", "triangles_asc", 0);
        var desc = DFreelandApiClient.Search(catalog, "", "", "triangles_desc", 0);
        bool ascOk = true, descOk = true;
        for (int i = 1; i < asc.Count; i++)
        {
            long a = DFreelandJson.GetLong(DFreelandJson.GetObject(asc[i - 1], "specs"), "triangles");
            long b = DFreelandJson.GetLong(DFreelandJson.GetObject(asc[i], "specs"), "triangles");
            if (a > b) ascOk = false;
        }
        for (int i = 1; i < desc.Count; i++)
        {
            long a = DFreelandJson.GetLong(DFreelandJson.GetObject(desc[i - 1], "specs"), "triangles");
            long b = DFreelandJson.GetLong(DFreelandJson.GetObject(desc[i], "specs"), "triangles");
            if (a < b) descOk = false;
        }
        Check(ascOk && descOk, "search: triangle sort monotonic both directions");
        var newest = DFreelandApiClient.Search(catalog, "", "", "newest", 0);
        bool newestOk = true;
        for (int i = 1; i < newest.Count; i++)
        {
            string a = DFreelandJson.GetString(newest[i - 1], "updated_at");
            string b = DFreelandJson.GetString(newest[i], "updated_at");
            if (string.CompareOrdinal(a, b) < 0) newestOk = false;
        }
        Check(newestOk, "search: newest sort monotonic", DFreelandJson.GetString(newest[0], "updated_at"));
        var limited = DFreelandApiClient.Search(catalog, "", "", "quality", 5);
        Check(limited.Count == 5, "search: limit respected");
        var byName = DFreelandApiClient.Search(catalog, "", "", "name", 0);
        Check(byName.Count == 274, "search: name sort returns all");

        // ---------- 4. summary + file picks -----------------------
        var wine = DFreelandApiClient.FindById(catalog, "wine-cellar-cabinet-oak");
        Check(wine != null, "find: wine-cellar-cabinet-oak");
        var ws = DFreelandApiClient.AssetSummary(wine);
        Check(DFreelandJson.GetString(ws, "id") == "wine-cellar-cabinet-oak"
              && DFreelandJson.GetLong(ws, "triangles") == 116974
              && Math.Abs(DFreelandJson.GetDouble(ws, "dim_x") - 2.5) < 1e-6
              && Math.Abs(DFreelandJson.GetDouble(ws, "dim_y") - 0.81) < 1e-6
              && Math.Abs(DFreelandJson.GetDouble(ws, "dim_z") - 2.734) < 1e-6
              && DFreelandJson.GetLong(ws, "quality") == 97
              && DFreelandJson.GetString(ws, "license_id") == "CC BY 4.0"
              && DFreelandJson.GetString(ws, "page_url").Contains("/model/wine-cellar-cabinet-oak")
              && DFreelandJson.GetString(ws, "category_ko") == "가구"
              && DFreelandJson.GetBool(ws, "has_glb") && DFreelandJson.GetBool(ws, "has_obj"), "summary: wine cellar fields");
        var wglb = DFreelandJson.GetObject(ws, "glb");
        Check(wglb != null && DFreelandJson.GetString(wglb, "source") == "github_release" && DFreelandJson.GetString(wglb, "sha256").Length == 64 && DFreelandJson.GetString(wglb, "filename") == "furniture-14-wine-cellar-cabinet-oak.glb", "pickGlb: github release original", DFreelandJson.GetString(wglb, "sha256"));
        var wobj = DFreelandJson.GetObject(ws, "obj");
        Check(wobj != null && DFreelandJson.GetString(wobj, "filename") == "furniture-14-wine-cellar-cabinet-oak.obj"
              && DFreelandJson.GetObject(wobj, "mtl") != null && DFreelandJson.GetObject(wobj, "textures") != null, "pickObj: OBJ + MTL + TEXTURE_2K");
        Check(DFreelandApiClient.ThumbUrl("wine-cellar-cabinet-oak") == "https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/catalog/thumbs-jpg/wine-cellar-cabinet-oak.jpg", "thumbUrl: repo JPEG mirror");
        Check(DFreelandApiClient.ThumbCachePath("wine-cellar-cabinet-oak") == "Library/3DFreelandCache/thumbs/wine-cellar-cabinet-oak.jpg", "thumbCachePath: Library cache");
        Check(DFreelandApiClient.FormatNumber(116974) == "116,974", "formatNumber: 116,974");

        // community asset → web GLB
        Dictionary<string, object> community = null;
        foreach (object o in assets)
        {
            var a = (Dictionary<string, object>)o;
            var g = DFreelandApiClient.PickGlb(a);
            if (DFreelandJson.GetString(g, "source") == "web_glb" && DFreelandJson.GetLong(g, "bytes") > 0) { community = a; break; }
        }
        Check(community != null, "pickGlb: has web_glb fallback assets");
        if (community != null)
        {
            var cs = DFreelandApiClient.AssetSummary(community);
            var cg = DFreelandJson.GetObject(cs, "glb");
            Check(DFreelandJson.GetString(cg, "source") == "web_glb" && DFreelandJson.GetString(cg, "sha256") == "" && DFreelandJson.GetLong(cg, "bytes") > 0, "pickGlb: web_glb size only", DFreelandJson.GetString(cg, "url"));
            Check(!DFreelandJson.GetBool(cs, "has_obj"), "pickObj: community asset has no OBJ");
        }

        // ---------- 5. ResolveFormat ------------------------------
        Dictionary<string, object> both = MakeSummary(true, true);
        Dictionary<string, object> glbOnly = MakeSummary(true, false);
        Dictionary<string, object> objOnly = MakeSummary(false, true);
        Check(DFreelandImporter.ResolveFormat(both, DFreelandImportFormat.Auto, true) == "GLB", "resolve: auto + gltfast → GLB");
        Check(DFreelandImporter.ResolveFormat(both, DFreelandImportFormat.Auto, false) == "OBJ", "resolve: auto + no gltfast → OBJ fallback");
        Check(DFreelandImporter.ResolveFormat(glbOnly, DFreelandImportFormat.Auto, true) == "GLB", "resolve: auto glb-only");
        Check(DFreelandImporter.ResolveFormat(glbOnly, DFreelandImportFormat.Auto, false) == "GLB", "resolve: auto glb-only without gltfast → GLB (needs gltfast)");
        Check(DFreelandImporter.ResolveFormat(both, DFreelandImportFormat.Glb, false) == "GLB", "resolve: explicit GLB");
        Check(DFreelandImporter.ResolveFormat(both, DFreelandImportFormat.Obj, true) == "OBJ", "resolve: explicit OBJ");
        Check(DFreelandImporter.ResolveFormat(objOnly, DFreelandImportFormat.Glb, true) == "OBJ", "resolve: GLB requested but only OBJ → OBJ");
        Check(DFreelandImporter.ResolveFormat(glbOnly, DFreelandImportFormat.Obj, true) == "GLB", "resolve: OBJ requested but only GLB → GLB");
        Check(DFreelandImporter.ResolveFormat(MakeSummary(false, false), DFreelandImportFormat.Auto, true) == "", "resolve: nothing available → empty");
        Check(!DFreelandImporter.IsGltfastInstalled(true), "gltfast: not installed in test host");
        var meta = new DFreelandMetadata { titleKo = "와인 셀러", titleEn = "Wine Cellar", author = "최건주 (3DFreeland)", sourceUrl = "https://example/model/x" };
        Check(meta.GetAttributionText().Contains("CC BY 4.0") && meta.GetAttributionText().Contains("Wine Cellar"), "metadata: attribution text", meta.GetAttributionText());

        // ---------- 6. SHA-256 + file validation ------------------
        byte[] abc = Encoding.ASCII.GetBytes("abc");
        Check(DFreelandApiClient.Sha256Hex(abc) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "sha256: 'abc' vector");
        if (mtlPath.Length > 0 && File.Exists(mtlPath))
        {
            long mtlBytes = DFreelandJson.GetLong(DFreelandJson.GetObject(wobj, "mtl"), "bytes");
            string mtlSha = DFreelandJson.GetString(DFreelandJson.GetObject(wobj, "mtl"), "sha256");
            string err;
            bool ok = DFreelandImporter.ValidateFile(mtlPath, mtlBytes, mtlSha, "github_release", "wine-cellar-cabinet-oak", out err);
            Check(ok, "validateFile: real MTL matches catalog sha256/bytes", err.Length > 0 ? err : mtlSha.Substring(0, 12));
            Check(!DFreelandImporter.ValidateFile(mtlPath, mtlBytes + 1, mtlSha, "github_release", "wine-cellar-cabinet-oak", out err) && err.Contains("크기"), "validateFile: rejects wrong size", err);
            Check(!DFreelandImporter.ValidateFile(mtlPath, mtlBytes, new string('0', 64), "github_release", "wine-cellar-cabinet-oak", out err) && err.Contains("SHA-256"), "validateFile: rejects wrong sha", err);
            // web_glb record enforcement
            string webSha = DFreelandApiClient.Sha256HexFile(mtlPath);
            DFreelandApiClient.SaveVerifyRecord("unit-web-glb", "web_glb", "https://example/x.glb", mtlBytes, webSha);
            Check(DFreelandApiClient.ReadRecordedHash("unit-web-glb") == webSha, "verifyRecord: Save/Read roundtrip");
            Check(DFreelandImporter.ValidateFile(mtlPath, mtlBytes, "", "web_glb", "unit-web-glb", out err), "validateFile: web_glb matches recorded hash");
            DFreelandApiClient.SaveVerifyRecord("unit-web-glb", "web_glb", "https://example/x.glb", mtlBytes, new string('a', 64));
            Check(!DFreelandImporter.ValidateFile(mtlPath, mtlBytes, "", "web_glb", "unit-web-glb", out err) && err.Contains("이전에 기록"), "validateFile: web_glb rejects changed hash", err);
            Check(DFreelandApiClient.SafeFileName("../a b/한글") == ".._a_b___", "safeFileName: sanitizes", DFreelandApiClient.SafeFileName("../a b/한글"));
        }
        else
        {
            Console.WriteLine("SKIP  file validation (no mtl path)");
        }

        // ---------- 7. textures ZIP extraction --------------------
        if (texZip.Length > 0 && File.Exists(texZip))
        {
            string folder = Path.Combine(Directory.GetCurrentDirectory(), "df_unity_extract_" + Guid.NewGuid().ToString("N"));
            int extracted = DFreelandImporter.ExtractImages(texZip, folder);
            string[] files = Directory.GetFiles(folder);
            Check(extracted == 50 && files.Length == 50 && files.Any(f => f.EndsWith("whiteoak_alb.jpg")) && !files.Any(f => f.EndsWith(".txt")), "extractImages: 50 JPGs, no txt", "extracted=" + extracted);
            Directory.Delete(folder, true);
        }
        else
        {
            Console.WriteLine("SKIP  zip extraction (no textures zip path)");
        }

        // ---------- 8. offline cache files exist? ------------------
        string thumbsDir = Path.Combine(repo, "catalog", "thumbs-jpg");
        if (Directory.Exists(thumbsDir))
        {
            string[] jpgs = Directory.GetFiles(thumbsDir, "*.jpg");
            Check(jpgs.Length == 274, "thumbs: 274 JPEG mirrors", "count=" + jpgs.Length + ", MB=" + (jpgs.Sum(f => new FileInfo(f).Length) / 1e6).ToString("0.00"));
            bool allJpeg = true;
            foreach (string f in jpgs)
            {
                using (var fs = File.OpenRead(f))
                {
                    int b0 = fs.ReadByte(), b1 = fs.ReadByte(), b2 = fs.ReadByte();
                    if (!(b0 == 0xFF && b1 == 0xD8 && b2 == 0xFF)) { allJpeg = false; break; }
                }
            }
            Check(allJpeg, "thumbs: all files are JPEG (FFD8FF)");
            bool allIds = true;
            foreach (object o in assets)
            {
                string id = DFreelandJson.GetString((Dictionary<string, object>)o, "id");
                if (!File.Exists(Path.Combine(thumbsDir, id + ".jpg"))) { allIds = false; break; }
            }
            Check(allIds, "thumbs: every catalog asset has a thumbnail");
        }

        Console.WriteLine();
        Console.WriteLine("RESULT: " + _passed + " passed, " + _failures.Count + " failed");
        if (_failures.Count > 0)
        {
            foreach (string f in _failures) Console.WriteLine("  - " + f);
            return 1;
        }
        return 0;
    }

    private static Dictionary<string, object> MakeSummary(bool hasGlb, bool hasObj)
    {
        var s = new Dictionary<string, object>();
        s["id"] = "unit-test";
        s["has_glb"] = hasGlb;
        s["has_obj"] = hasObj;
        return s;
    }
}
