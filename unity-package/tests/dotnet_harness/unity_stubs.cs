// Compile-time stubs of the UnityEngine / UnityEditor API surface used by the
// 3DFreeland Unity package. Used ONLY to type-check the package sources with
// Roslyn outside of Unity and to run pure-logic unit tests. Not shipped.
using System;
using System.Collections;
using System.Collections.Generic;

namespace UnityEngine
{
    public class Object
    {
        public string name = "";
        public HideFlags hideFlags;
        public static void DestroyImmediate(Object obj) { }
        public static void Destroy(Object obj) { }
        public static T Instantiate<T>(T original) where T : Object { return original; }
        public static bool operator ==(Object a, Object b) { return ReferenceEquals(a, b); }
        public static bool operator !=(Object a, Object b) { return !ReferenceEquals(a, b); }
        public override bool Equals(object o) { return ReferenceEquals(this, o); }
        public override int GetHashCode() { return base.GetHashCode(); }
    }

    [Flags]
    public enum HideFlags { None = 0, HideAndDontSave = 61 }

    public static class Debug
    {
        public static void Log(object msg) { Console.WriteLine(msg); }
        public static void LogWarning(object msg) { Console.WriteLine("WARN: " + msg); }
        public static void LogError(object msg) { Console.WriteLine("ERROR: " + msg); }
    }

    public static class Application
    {
        public static void OpenURL(string url) { Console.WriteLine("OpenURL " + url); }
    }

    public struct Vector2
    {
        public float x, y;
        public Vector2(float x, float y) { this.x = x; this.y = y; }
        public static Vector2 zero { get { return new Vector2(0f, 0f); } }
        public static Vector2 operator +(Vector2 a, Vector2 b) { return new Vector2(a.x + b.x, a.y + b.y); }
        public static Vector2 operator -(Vector2 a, Vector2 b) { return new Vector2(a.x - b.x, a.y - b.y); }
    }

    public struct Vector3
    {
        public float x, y, z;
        public Vector3(float x, float y, float z) { this.x = x; this.y = y; this.z = z; }
        public static Vector3 zero { get { return new Vector3(0f, 0f, 0f); } }
        public static Vector3 operator +(Vector3 a, Vector3 b) { return new Vector3(a.x + b.x, a.y + b.y, a.z + b.z); }
        public static Vector3 operator -(Vector3 a, Vector3 b) { return new Vector3(a.x - b.x, a.y - b.y, a.z - b.z); }
        public static Vector3 operator *(Vector3 a, float d) { return new Vector3(a.x * d, a.y * d, a.z * d); }
        public static bool operator ==(Vector3 a, Vector3 b) { return a.x == b.x && a.y == b.y && a.z == b.z; }
        public static bool operator !=(Vector3 a, Vector3 b) { return !(a == b); }
        public override bool Equals(object o) { return o is Vector3 && this == (Vector3)o; }
        public override int GetHashCode() { return base.GetHashCode(); }
    }

    public struct Rect
    {
        public float x, y, width, height;
        public Rect(float x, float y, float width, float height) { this.x = x; this.y = y; this.width = width; this.height = height; }
        public float xMax { get { return x + width; } }
        public float yMax { get { return y + height; } }
        public bool Contains(Vector2 p) { return p.x >= x && p.x <= x + width && p.y >= y && p.y <= y + height; }
    }

    public struct Color
    {
        public float r, g, b, a;
        public Color(float r, float g, float b, float a) { this.r = r; this.g = g; this.b = b; this.a = a; }
        public static Color white { get { return new Color(1, 1, 1, 1); } }
    }

    public struct Bounds
    {
        public Vector3 center;
        public Vector3 size;
        public Bounds(Vector3 center, Vector3 size) { this.center = center; this.size = size; }
        public Vector3 min { get { return center - size * 0.5f; } }
        public Vector3 max { get { return center + size * 0.5f; } }
        public void Encapsulate(Bounds b) { }
        public void Encapsulate(Vector3 p) { }
    }

    public static class Mathf
    {
        public static float Clamp01(float v) { return v < 0f ? 0f : (v > 1f ? 1f : v); }
        public static int Clamp(int v, int min, int max) { return v < min ? min : (v > max ? max : v); }
        public static float Min(float a, float b) { return a < b ? a : b; }
        public static float Max(float a, float b) { return a > b ? a : b; }
    }

    public enum TextAnchor { UpperLeft, UpperCenter, UpperRight, MiddleLeft, MiddleCenter, MiddleRight, LowerLeft, LowerCenter, LowerRight }
    public enum TextClipping { Overflow, Clip }
    public enum ScaleMode { StretchToFill, ScaleAndCrop, ScaleToFit }
    public enum TextureFormat { RGBA32 }
    public enum TextureWrapMode { Repeat, Clamp }
    public enum FilterMode { Point, Bilinear, Trilinear }

    public class Texture : Object { public int width = 4; public int height = 4; }

    public class Texture2D : Texture
    {
        public Texture2D(int width, int height) { this.width = width; this.height = height; }
        public Texture2D(int width, int height, TextureFormat format, bool mipChain) { this.width = width; this.height = height; }
        public TextureWrapMode wrapMode;
        public FilterMode filterMode;
        public bool LoadImage(byte[] data, bool markNonReadable) { return false; }
    }

    public static class ImageConversion
    {
        public static bool LoadImage(this Texture2D tex, byte[] data, bool markNonReadable = false) { return false; }
    }

    public class Component : Object
    {
        public Transform transform { get { return null; } }
        public GameObject gameObject { get { return null; } }
        public T GetComponent<T>() { return default(T); }
        public T[] GetComponentsInChildren<T>(bool includeInactive) { return new T[0]; }
    }

    public class Behaviour : Component { public bool enabled; }
    public class MonoBehaviour : Behaviour { }

    public class Transform : Component
    {
        public Vector3 position;
        public Vector3 localPosition;
        public void SetParent(Transform parent, bool worldPositionStays) { }
    }

    public class GameObject : Object
    {
        public Transform transform { get { return null; } }
        public GameObject() { }
        public GameObject(string name) { this.name = name; }
        public T AddComponent<T>() where T : Component, new() { return new T(); }
        public T GetComponent<T>() { return default(T); }
        public T[] GetComponentsInChildren<T>(bool includeInactive) { return new T[0]; }
    }

    public class Renderer : Component
    {
        public Bounds bounds;
    }

    public abstract class YieldInstruction { }
    public class CustomYieldInstruction : IEnumerator
    {
        public virtual bool keepWaiting { get { return false; } }
        public object Current { get { return null; } }
        public bool MoveNext() { return keepWaiting; }
        public void Reset() { }
    }

    [AttributeUsage(AttributeTargets.Field)] public class HeaderAttribute : Attribute { public HeaderAttribute(string header) { } }
    [AttributeUsage(AttributeTargets.Field)] public class TooltipAttribute : Attribute { public TooltipAttribute(string tooltip) { } }
    [AttributeUsage(AttributeTargets.Class)] public class AddComponentMenu : Attribute { public AddComponentMenu(string menuName) { } }
    [AttributeUsage(AttributeTargets.Class)] public class DisallowMultipleComponent : Attribute { }

    public class GUIContent
    {
        public string text;
        public static GUIContent none = new GUIContent("");
        public GUIContent() { }
        public GUIContent(string text) { this.text = text; }
        public GUIContent(string text, string tooltip) { this.text = text; }
    }

    public class GUIStyleState
    {
        public Color textColor;
        public Texture2D background;
    }

    public class RectOffset
    {
        public RectOffset(int left, int right, int top, int bottom) { }
    }

    public class GUIStyle
    {
        public static GUIStyle none = new GUIStyle();
        public GUIStyleState normal = new GUIStyleState();
        public GUIStyleState hover = new GUIStyleState();
        public GUIStyleState active = new GUIStyleState();
        public int fontSize;
        public TextAnchor alignment;
        public TextClipping clipping;
        public bool wordWrap;
        public bool richText;
        public FontStyle fontStyle;
        public RectOffset padding = new RectOffset(0, 0, 0, 0);
        public RectOffset margin = new RectOffset(0, 0, 0, 0);
        public float fixedWidth;
        public float fixedHeight;
        public GUIStyle() { }
        public GUIStyle(GUIStyle other) { }
    }

    public enum FontStyle { Normal, Bold, Italic, BoldAndItalic }

    public class GUILayoutOption { }

    public static class GUILayout
    {
        public static void Label(string text, params GUILayoutOption[] options) { }
        public static void Label(string text, GUIStyle style, params GUILayoutOption[] options) { }
        public static bool Button(string text, params GUILayoutOption[] options) { return false; }
        public static bool Button(string text, GUIStyle style, params GUILayoutOption[] options) { return false; }
        public static bool Toggle(bool value, string text, GUIStyle style, params GUILayoutOption[] options) { return value; }
        public static bool Toggle(bool value, string text, params GUILayoutOption[] options) { return value; }
        public static void Space(float pixels) { }
        public static void FlexibleSpace() { }
        public static GUILayoutOption Width(float width) { return new GUILayoutOption(); }
        public static GUILayoutOption Height(float height) { return new GUILayoutOption(); }
        public static GUILayoutOption MinWidth(float minWidth) { return new GUILayoutOption(); }
        public static GUILayoutOption ExpandWidth(bool expand) { return new GUILayoutOption(); }
        public static GUILayoutOption ExpandHeight(bool expand) { return new GUILayoutOption(); }
    }

    public static class GUILayoutUtility
    {
        public static Rect GetRect(float width, float height, params GUILayoutOption[] options) { return new Rect(0, 0, width, height); }
        public static Rect GetRect(float width, float height, GUIStyle style, params GUILayoutOption[] options) { return new Rect(0, 0, width, height); }
        public static Rect GetRect(GUIContent content, GUIStyle style, params GUILayoutOption[] options) { return new Rect(0, 0, 10, 10); }
        public static Rect GetLastRect() { return new Rect(0, 0, 10, 10); }
    }

    public enum EventType { Layout, Repaint, MouseDown, MouseUp, MouseMove, KeyDown, KeyUp, Used, Ignore }
    public enum MouseCursor { Arrow, Link }

    public class Event
    {
        public static Event current = new Event();
        public EventType type;
        public Vector2 mousePosition;
        public void Use() { }
    }

    public static class GUI
    {
        public static bool enabled = true;
        public static Color color;
        public static Color backgroundColor;
        public static bool Button(Rect position, GUIContent content, GUIStyle style) { return false; }
        public static bool Button(Rect position, string text) { return false; }
        public static void Label(Rect position, string text, GUIStyle style) { }
        public static void DrawTexture(Rect position, Texture image, ScaleMode scaleMode, bool alphaBlend) { }
        public static void FocusControl(string name) { }
    }

    namespace SceneManagement
    {
        public struct Scene
        {
            public bool isLoaded { get { return true; } }
            public bool IsValid() { return true; }
            public string name { get { return "test"; } }
        }

        public static class SceneManager
        {
            public static Scene GetActiveScene() { return new Scene(); }
        }
    }

    namespace Networking
    {
        public class DownloadHandler : IDisposable
        {
            public byte[] data { get { return new byte[0]; } }
            public string text { get { return ""; } }
            public void Dispose() { }
        }

        public class DownloadHandlerFile : DownloadHandler
        {
            public DownloadHandlerFile(string path) { }
            public DownloadHandlerFile(string path, bool append) { }
        }

        public class UploadHandler : IDisposable { public void Dispose() { } }
        public class UnityWebRequestAsyncOperation : YieldInstruction { public bool isDone; }

        public class UnityWebRequest : IDisposable
        {
            public enum Result { InProgress, Success, ConnectionError, ProtocolError, DataProcessingError }
            public const string kHttpVerbGET = "GET";
            public int timeout;
            public DownloadHandler downloadHandler;
            public Result result;
            public float downloadProgress { get { return 0f; } }
            public bool isDone { get { return true; } }
            public long responseCode { get { return 0; } }
            public string error { get { return ""; } }
            public static UnityWebRequest Get(string uri) { return new UnityWebRequest(); }
            public UnityWebRequest() { }
            public UnityWebRequest(string url, string method, DownloadHandler downloadHandler, UploadHandler uploadHandler) { }
            public void SetRequestHeader(string name, string value) { }
            public UnityWebRequestAsyncOperation SendWebRequest() { return new UnityWebRequestAsyncOperation(); }
            public void Abort() { }
            public void Dispose() { }
        }
    }
}

namespace UnityEditor
{
    using UnityEngine;
    using UnityEngine.SceneManagement;

    public enum MessageType { None, Info, Warning, Error }
    public enum ImportAssetOptions { Default = 0, ForceUpdate = 1, ForceSynchronousImport = 8 }

    public class EditorWindow : ScriptableObject
    {
        public GUIContent titleContent;
        public Vector2 minSize;
        public Rect position;
        public void Show() { }
        public void Close() { }
        public void Repaint() { }
        public void Focus() { }
        public static T GetWindow<T>(string title) where T : EditorWindow { return Activator.CreateInstance<T>(); }
        public static T GetWindow<T>(bool utility, string title, bool focus) where T : EditorWindow { return Activator.CreateInstance<T>(); }
        public static T GetWindow<T>() where T : EditorWindow { return Activator.CreateInstance<T>(); }
    }

    public class ScriptableObject : UnityEngine.Object
    {
        public static T CreateInstance<T>() where T : ScriptableObject { return Activator.CreateInstance<T>(); }
    }

    public static class EditorStyles
    {
        public static GUIStyle label = new GUIStyle();
        public static GUIStyle boldLabel = new GUIStyle();
        public static GUIStyle miniLabel = new GUIStyle();
        public static GUIStyle miniBoldLabel = new GUIStyle();
        public static GUIStyle largeLabel = new GUIStyle();
        public static GUIStyle helpBox = new GUIStyle();
        public static GUIStyle toolbar = new GUIStyle();
        public static GUIStyle toolbarTextField = new GUIStyle();
        public static GUIStyle toolbarPopup = new GUIStyle();
        public static GUIStyle toolbarButton = new GUIStyle();
        public static GUIStyle miniButton = new GUIStyle();
        public static GUIStyle wordWrappedMiniLabel = new GUIStyle();
        public static GUIStyle wordWrappedLabel = new GUIStyle();
    }

    public static class EditorPrefs
    {
        private static readonly Dictionary<string, object> Store = new Dictionary<string, object>();
        public static int GetInt(string key, int defaultValue = 0) { object v; return Store.TryGetValue(key, out v) ? (int)v : defaultValue; }
        public static void SetInt(string key, int value) { Store[key] = value; }
        public static bool GetBool(string key, bool defaultValue = false) { object v; return Store.TryGetValue(key, out v) ? (bool)v : defaultValue; }
        public static void SetBool(string key, bool value) { Store[key] = value; }
        public static string GetString(string key, string defaultValue = "") { object v; return Store.TryGetValue(key, out v) ? (string)v : defaultValue; }
        public static void SetString(string key, string value) { Store[key] = value; }
    }

    public static class EditorApplication
    {
        public delegate void CallbackFunction();
        public static CallbackFunction update;
        public static CallbackFunction delayCall;
        public static bool isCompiling = false;
        public static bool isUpdating = false;
        public static double timeSinceStartup { get { return 0.0; } }
    }

    public static class EditorGUI
    {
        public static void BeginChangeCheck() { }
        public static bool EndChangeCheck() { return false; }
        public static void DrawRect(Rect rect, Color color) { }
        public static void ProgressBar(Rect position, float value, string text) { }
    }

    public static class EditorGUIUtility
    {
        public static string systemCopyBuffer = "";
        public static float singleLineHeight { get { return 18f; } }
        public static void AddCursorRect(Rect position, MouseCursor cursor) { }
        public static void PingObject(UnityEngine.Object obj) { }
    }

    public static class EditorGUILayout
    {
        public static void BeginHorizontal(params GUILayoutOption[] options) { }
        public static void BeginHorizontal(GUIStyle style, params GUILayoutOption[] options) { }
        public static void EndHorizontal() { }
        public static void BeginVertical(params GUILayoutOption[] options) { }
        public static void BeginVertical(GUIStyle style, params GUILayoutOption[] options) { }
        public static void EndVertical() { }
        public static string TextField(string text, params GUILayoutOption[] options) { return text; }
        public static string TextField(string text, GUIStyle style, params GUILayoutOption[] options) { return text; }
        public static int Popup(int selectedIndex, string[] displayedOptions, params GUILayoutOption[] options) { return selectedIndex; }
        public static int Popup(int selectedIndex, string[] displayedOptions, GUIStyle style, params GUILayoutOption[] options) { return selectedIndex; }
        public static bool ToggleLeft(string label, bool value, params GUILayoutOption[] options) { return value; }
        public static void HelpBox(string message, MessageType type) { }
        public static Vector2 BeginScrollView(Vector2 scrollPosition, params GUILayoutOption[] options) { return scrollPosition; }
        public static void EndScrollView() { }
        public static void LabelField(string label, params GUILayoutOption[] options) { }
        public static void LabelField(string label, GUIStyle style, params GUILayoutOption[] options) { }
        public static void Space() { }
    }

    public static class EditorUtility
    {
        public static int DisplayDialogComplex(string title, string message, string ok, string cancel, string alt) { return 1; }
        public static bool DisplayDialog(string title, string message, string ok) { return false; }
        public static bool DisplayDialog(string title, string message, string ok, string cancel) { return false; }
        public static void RevealInFinder(string path) { }
    }

    public static class AssetDatabase
    {
        public static T LoadAssetAtPath<T>(string assetPath) where T : UnityEngine.Object { return null; }
        public static void ImportAsset(string path, ImportAssetOptions options = ImportAssetOptions.Default) { }
        public static void Refresh() { }
        public static bool IsValidFolder(string path) { return false; }
        public static string CreateFolder(string parentFolder, string newFolderName) { return ""; }
    }

    public static class PrefabUtility
    {
        public static UnityEngine.Object InstantiatePrefab(UnityEngine.Object assetComponentOrGameObject) { return null; }
    }

    public static class Undo
    {
        public static void RegisterCreatedObjectUndo(UnityEngine.Object objectToUndo, string name) { }
        public static void RecordObject(UnityEngine.Object objectToUndo, string name) { }
    }

    public static class Selection
    {
        public static GameObject activeGameObject;
    }

    public class MenuItem : Attribute
    {
        public MenuItem(string itemName) { }
        public MenuItem(string itemName, bool isValidateFunction) { }
        public MenuItem(string itemName, bool isValidateFunction, int priority) { }
    }

    public static class EditorSceneManager
    {
        public static void MarkSceneDirty(Scene scene) { }
    }

    namespace PackageManager
    {
        public enum StatusCode { InProgress, Success, Failure, Error }

        public class Error
        {
            public string message = "";
            public int errorCode = 0;
        }

        public class PackageInfo
        {
            public string name = "";
            public string version = "";
        }

        namespace Requests
        {
            public abstract class Request
            {
                public bool IsCompleted { get { return true; } }
                public StatusCode Status { get { return StatusCode.Success; } }
                public Error Error { get { return null; } }
            }

            public class AddRequest : Request
            {
                public PackageManager.PackageInfo Result { get { return new PackageManager.PackageInfo(); } }
            }
        }

        public static class Client
        {
            public static Requests.AddRequest Add(string identifier) { return new Requests.AddRequest(); }
        }
    }
}
