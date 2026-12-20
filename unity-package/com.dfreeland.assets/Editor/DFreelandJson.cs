// 3DFreeland Free 3D Assets — Unity Editor plugin (MIT License)
// https://github.com/rjswnto789-sketch/3dfreeland-assets
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace DFreeland.Assets.Editor
{
    /// <summary>
    /// Small dependency-free JSON reader/writer.
    ///
    /// Unity's JsonUtility cannot read the open-ended <c>api/v1/assets.json</c> catalog
    /// (nested dictionaries keyed by asset id, arrays of mixed values, nullable numbers),
    /// so the plugin ships this ~250-line parser instead of pulling in a third-party package.
    ///
    /// Parsed values are: Dictionary&lt;string, object&gt;, List&lt;object&gt;, string,
    /// double (all JSON numbers), bool and null.
    /// </summary>
    public static class DFreelandJson
    {
        private const int MaxDepth = 128;

        // ------------------------------------------------------------------
        //  Parsing
        // ------------------------------------------------------------------

        public static bool TryParse(string text, out object value, out string error)
        {
            value = null;
            error = "";
            if (string.IsNullOrEmpty(text))
            {
                error = "빈 JSON 문자열입니다";
                return false;
            }
            try
            {
                value = new Parser(text).ParseDocument();
                return true;
            }
            catch (Exception ex)
            {
                value = null;
                error = ex.Message;
                return false;
            }
        }

        public static object Parse(string text)
        {
            object value;
            string error;
            if (!TryParse(text, out value, out error))
            {
                throw new FormatException("JSON 파싱 실패: " + error);
            }
            return value;
        }

        private sealed class Parser
        {
            private readonly string _s;
            private int _i;

            public Parser(string s)
            {
                _s = s;
                _i = (s.Length > 0 && s[0] == '\uFEFF') ? 1 : 0;
            }

            public object ParseDocument()
            {
                SkipWs();
                object value = ParseValue(0);
                SkipWs();
                if (_i != _s.Length)
                {
                    throw Error("JSON 끝에 예상치 못한 문자가 있습니다");
                }
                return value;
            }

            private FormatException Error(string message)
            {
                return new FormatException(message + " (위치 " + _i + ")");
            }

            private void SkipWs()
            {
                while (_i < _s.Length)
                {
                    char c = _s[_i];
                    if (c == ' ' || c == '\t' || c == '\n' || c == '\r') _i++;
                    else break;
                }
            }

            private void Expect(string literal)
            {
                if (_i + literal.Length > _s.Length || string.CompareOrdinal(_s, _i, literal, 0, literal.Length) != 0)
                {
                    throw Error("'" + literal + "'가 필요합니다");
                }
                _i += literal.Length;
            }

            private object ParseValue(int depth)
            {
                if (depth > MaxDepth) throw Error("JSON 중첩 깊이가 너무 깊습니다");
                SkipWs();
                if (_i >= _s.Length) throw Error("JSON이 예기치 않게 끝났습니다");
                char c = _s[_i];
                switch (c)
                {
                    case '{': return ParseObject(depth);
                    case '[': return ParseArray(depth);
                    case '"': return ParseString();
                    case 't': Expect("true"); return true;
                    case 'f': Expect("false"); return false;
                    case 'n': Expect("null"); return null;
                    default:
                        if (c == '-' || (c >= '0' && c <= '9')) return ParseNumber();
                        throw Error("알 수 없는 문자 '" + c + "'");
                }
            }

            private Dictionary<string, object> ParseObject(int depth)
            {
                var dict = new Dictionary<string, object>(StringComparer.Ordinal);
                _i++; // {
                SkipWs();
                if (_i < _s.Length && _s[_i] == '}')
                {
                    _i++;
                    return dict;
                }
                while (true)
                {
                    SkipWs();
                    if (_i >= _s.Length || _s[_i] != '"') throw Error("객체의 키는 문자열이어야 합니다");
                    string key = ParseString();
                    SkipWs();
                    if (_i >= _s.Length || _s[_i] != ':') throw Error("':'가 필요합니다");
                    _i++;
                    object value = ParseValue(depth + 1);
                    dict[key] = value;
                    SkipWs();
                    if (_i >= _s.Length) throw Error("객체가 닫히지 않았습니다");
                    char c = _s[_i];
                    if (c == ',')
                    {
                        _i++;
                        continue;
                    }
                    if (c == '}')
                    {
                        _i++;
                        break;
                    }
                    throw Error("객체에서 ',' 또는 '}'가 필요합니다");
                }
                return dict;
            }

            private List<object> ParseArray(int depth)
            {
                var list = new List<object>();
                _i++; // [
                SkipWs();
                if (_i < _s.Length && _s[_i] == ']')
                {
                    _i++;
                    return list;
                }
                while (true)
                {
                    object value = ParseValue(depth + 1);
                    list.Add(value);
                    SkipWs();
                    if (_i >= _s.Length) throw Error("배열이 닫히지 않았습니다");
                    char c = _s[_i];
                    if (c == ',')
                    {
                        _i++;
                        continue;
                    }
                    if (c == ']')
                    {
                        _i++;
                        break;
                    }
                    throw Error("배열에서 ',' 또는 ']'가 필요합니다");
                }
                return list;
            }

            private string ParseString()
            {
                _i++; // opening quote
                var sb = new StringBuilder(32);
                while (true)
                {
                    if (_i >= _s.Length) throw Error("문자열이 닫히지 않았습니다");
                    char c = _s[_i++];
                    if (c == '"') break;
                    if (c != '\\')
                    {
                        sb.Append(c);
                        continue;
                    }
                    if (_i >= _s.Length) throw Error("잘못된 이스케이프 시퀀스입니다");
                    char e = _s[_i++];
                    switch (e)
                    {
                        case '"': sb.Append('"'); break;
                        case '\\': sb.Append('\\'); break;
                        case '/': sb.Append('/'); break;
                        case 'b': sb.Append('\b'); break;
                        case 'f': sb.Append('\f'); break;
                        case 'n': sb.Append('\n'); break;
                        case 'r': sb.Append('\r'); break;
                        case 't': sb.Append('\t'); break;
                        case 'u':
                            if (_i + 4 > _s.Length) throw Error("잘못된 \\u 이스케이프입니다");
                            int code = 0;
                            for (int k = 0; k < 4; k++)
                            {
                                int d = HexValue(_s[_i + k]);
                                if (d < 0) throw Error("잘못된 \\u 이스케이프입니다");
                                code = (code << 4) | d;
                            }
                            _i += 4;
                            sb.Append((char)code);
                            break;
                        default:
                            throw Error("알 수 없는 이스케이프 \\" + e);
                    }
                }
                return sb.ToString();
            }

            private object ParseNumber()
            {
                int start = _i;
                if (_s[_i] == '-') _i++;
                while (_i < _s.Length && _s[_i] >= '0' && _s[_i] <= '9') _i++;
                if (_i < _s.Length && _s[_i] == '.')
                {
                    _i++;
                    while (_i < _s.Length && _s[_i] >= '0' && _s[_i] <= '9') _i++;
                }
                if (_i < _s.Length && (_s[_i] == 'e' || _s[_i] == 'E'))
                {
                    _i++;
                    if (_i < _s.Length && (_s[_i] == '+' || _s[_i] == '-')) _i++;
                    while (_i < _s.Length && _s[_i] >= '0' && _s[_i] <= '9') _i++;
                }
                string token = _s.Substring(start, _i - start);
                double d;
                if (!double.TryParse(token, NumberStyles.Float, CultureInfo.InvariantCulture, out d))
                {
                    throw Error("잘못된 숫자 '" + token + "'");
                }
                return d;
            }

            private static int HexValue(char c)
            {
                if (c >= '0' && c <= '9') return c - '0';
                if (c >= 'a' && c <= 'f') return c - 'a' + 10;
                if (c >= 'A' && c <= 'F') return c - 'A' + 10;
                return -1;
            }
        }

        // ------------------------------------------------------------------
        //  Writing
        // ------------------------------------------------------------------

        public static string Stringify(object value)
        {
            var sb = new StringBuilder(256);
            WriteValue(sb, value);
            return sb.ToString();
        }

        private static void WriteValue(StringBuilder sb, object value)
        {
            if (value == null)
            {
                sb.Append("null");
                return;
            }
            string s = value as string;
            if (s != null)
            {
                WriteString(sb, s);
                return;
            }
            if (value is bool)
            {
                sb.Append(((bool)value) ? "true" : "false");
                return;
            }
            var dict = value as IDictionary<string, object>;
            if (dict != null)
            {
                sb.Append('{');
                bool first = true;
                foreach (KeyValuePair<string, object> kv in dict)
                {
                    if (!first) sb.Append(',');
                    first = false;
                    WriteString(sb, kv.Key);
                    sb.Append(':');
                    WriteValue(sb, kv.Value);
                }
                sb.Append('}');
                return;
            }
            var legacy = value as IDictionary;
            if (legacy != null)
            {
                sb.Append('{');
                bool first = true;
                foreach (DictionaryEntry entry in legacy)
                {
                    if (!first) sb.Append(',');
                    first = false;
                    WriteString(sb, Convert.ToString(entry.Key, CultureInfo.InvariantCulture));
                    sb.Append(':');
                    WriteValue(sb, entry.Value);
                }
                sb.Append('}');
                return;
            }
            var list = value as IEnumerable;
            if (list != null)
            {
                sb.Append('[');
                bool first = true;
                foreach (object item in list)
                {
                    if (!first) sb.Append(',');
                    first = false;
                    WriteValue(sb, item);
                }
                sb.Append(']');
                return;
            }
            if (value is double || value is float || value is int || value is long || value is uint || value is short || value is byte || value is decimal)
            {
                double d = Convert.ToDouble(value, CultureInfo.InvariantCulture);
                if (double.IsNaN(d) || double.IsInfinity(d))
                {
                    sb.Append("null");
                }
                else if (d == Math.Floor(d) && Math.Abs(d) < 1e15)
                {
                    sb.Append(((long)d).ToString(CultureInfo.InvariantCulture));
                }
                else
                {
                    sb.Append(d.ToString("R", CultureInfo.InvariantCulture));
                }
                return;
            }
            WriteString(sb, Convert.ToString(value, CultureInfo.InvariantCulture));
        }

        private static void WriteString(StringBuilder sb, string s)
        {
            sb.Append('"');
            for (int i = 0; i < s.Length; i++)
            {
                char c = s[i];
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\b': sb.Append("\\b"); break;
                    case '\f': sb.Append("\\f"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (c < 0x20)
                        {
                            sb.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
                        }
                        else
                        {
                            sb.Append(c);
                        }
                        break;
                }
            }
            sb.Append('"');
        }

        // ------------------------------------------------------------------
        //  Null-safe accessors
        // ------------------------------------------------------------------

        public static Dictionary<string, object> AsObject(object value)
        {
            return value as Dictionary<string, object>;
        }

        public static List<object> AsArray(object value)
        {
            return value as List<object>;
        }

        public static Dictionary<string, object> GetObject(Dictionary<string, object> obj, string key)
        {
            if (obj == null) return null;
            object v;
            if (!obj.TryGetValue(key, out v)) return null;
            return v as Dictionary<string, object>;
        }

        public static List<object> GetArray(Dictionary<string, object> obj, string key)
        {
            if (obj == null) return null;
            object v;
            if (!obj.TryGetValue(key, out v)) return null;
            return v as List<object>;
        }

        public static string GetString(Dictionary<string, object> obj, string key, string fallback = "")
        {
            if (obj == null) return fallback;
            object v;
            if (!obj.TryGetValue(key, out v) || v == null) return fallback;
            string s = v as string;
            if (s != null) return s;
            return Convert.ToString(v, CultureInfo.InvariantCulture);
        }

        public static double GetDouble(Dictionary<string, object> obj, string key, double fallback = 0.0)
        {
            if (obj == null) return fallback;
            object v;
            if (!obj.TryGetValue(key, out v) || v == null) return fallback;
            if (v is double) return (double)v;
            if (v is float) return (float)v;
            if (v is int) return (int)v;
            if (v is long) return (long)v;
            if (v is bool) return ((bool)v) ? 1.0 : 0.0;
            string s = v as string;
            if (s != null)
            {
                double parsed;
                if (double.TryParse(s.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out parsed)) return parsed;
            }
            return fallback;
        }

        public static long GetLong(Dictionary<string, object> obj, string key, long fallback = 0)
        {
            if (obj == null) return fallback;
            object v;
            if (!obj.TryGetValue(key, out v) || v == null) return fallback;
            if (v is int) return (int)v;
            if (v is long) return (long)v;
            if (v is double)
            {
                double d = (double)v;
                if (double.IsNaN(d) || double.IsInfinity(d)) return fallback;
                return (long)Math.Round(d, MidpointRounding.AwayFromZero);
            }
            if (v is float)
            {
                float f = (float)v;
                if (float.IsNaN(f) || float.IsInfinity(f)) return fallback;
                return (long)Math.Round(f, MidpointRounding.AwayFromZero);
            }
            if (v is bool) return ((bool)v) ? 1 : 0;
            string s = v as string;
            if (s != null)
            {
                long l;
                if (long.TryParse(s.Trim(), NumberStyles.Integer, CultureInfo.InvariantCulture, out l)) return l;
                double d2;
                if (double.TryParse(s.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out d2)) return (long)Math.Round(d2);
            }
            return fallback;
        }

        public static bool GetBool(Dictionary<string, object> obj, string key, bool fallback = false)
        {
            if (obj == null) return fallback;
            object v;
            if (!obj.TryGetValue(key, out v) || v == null) return fallback;
            if (v is bool) return (bool)v;
            if (v is double) return (double)v != 0.0;
            string s = v as string;
            if (s != null)
            {
                string t = s.Trim().ToLowerInvariant();
                if (t == "true" || t == "1") return true;
                if (t == "false" || t == "0") return false;
            }
            return fallback;
        }
    }
}
