# -*- coding: utf-8 -*-
"""3DFreeland Python SDK client (standard library only)."""
import os, json, hashlib, urllib.request, urllib.parse, urllib.error

from . import _server

SDK_VERSION = '2.2.0'
DEFAULT_RAW_BASE = _server.RAW_BASE
DEFAULT_ASSETS_URL = _server.DEFAULT_ASSETS_URL


class Asset(dict):
    """dict with attribute access: a['id'] == a.id."""
    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k)

    def __setattr__(self, k, v):
        self[k] = v


class SearchResult(Asset):
    """Search result: .results (list[Asset]), .count, .suggestions, .fallback, .raw."""
    @property
    def assets(self):
        return self['results']


def _wrap(obj):
    if isinstance(obj, dict):
        return Asset({k: _wrap(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return [_wrap(v) for v in obj]
    return obj


class Client:
    """3DFreeland AI Agent Asset Network client.

    Data source: static JSON on GitHub raw (https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json).
    You can also point at a local assets.json file: Client(data_url='./assets.json').
    """

    def __init__(self, data_url=None, timeout=30):
        self.data_url = data_url or os.environ.get('DF_ASSETS_URL') or DEFAULT_ASSETS_URL
        self._server = _server.DFServer(self.data_url)
        self._timeout = timeout
        self._idx = self._server.idx()

    # ---------- metadata ----------
    @property
    def asset_count(self):
        return len(self._idx['data'].get('assets', []))

    @property
    def categories(self):
        return self._idx['data'].get('categories', [])

    @property
    def usecases(self):
        return self._idx['data'].get('usecases', [])

    def tools(self):
        """MCP tool definitions (same 10 tools served by the MCP server)."""
        return _server._tools(self._idx)

    def call_tool(self, name, arguments=None):
        return _wrap(_server._call_tool(self._idx, name, arguments or {}))

    # ---------- tools ----------
    def search(self, query, category=None, license=None, format=None, module_spec=None, usecase=None,
               max_triangles=None, limit=6, sort='relevance'):
        """Search assets by natural language (Korean/English). Returns SearchResult (dict subclass).
        Search failures return results=[] with suggestions populated and fallback=True."""
        args = {'query': query, 'limit': limit, 'sort': sort}
        for k, v in (('category', category), ('license', license), ('format', format), ('module_spec', module_spec),
                     ('usecase', usecase), ('max_triangles', max_triangles)):
            if v is not None:
                args[k] = v
        res = _server.tool_search(self._idx, args)
        res['results'] = [Asset(r) for r in res.get('results', [])]
        if 'suggestions' in res:
            res['suggestions'] = [Asset(r) for r in res['suggestions']]
        return SearchResult(res)

    def get(self, asset_id, include_similar=False):
        """Full metadata for one asset by id (specs, files, license, attribution)."""
        out = _server.tool_get(self._idx, {'id': asset_id, 'include_similar': include_similar})
        if 'error' in out:
            raise KeyError(out['error'] + (' — did you mean: %s' % out['did_you_mean'] if out.get('did_you_mean') else ''))
        return _wrap(out)

    def ready(self, query=None, usecase=None, format=None, license=None, max_triangles=None, module_spec=None, asset_id=None):
        """One-call result: best asset + best format + direct download URL + usage snippets + attribution."""
        args = {'query': query or '', 'usecase': usecase, 'format': format, 'license': license,
                'max_triangles': max_triangles, 'module_spec': module_spec, 'asset_id': asset_id}
        out = _server.tool_ready(self._idx, {k: v for k, v in args.items() if v is not None})
        if 'error' in out:
            raise LookupError(out['error'])
        return _wrap(out)

    def batch(self, ids=None, query=None, limit=5, formats=None, **filters):
        """Batch lookup + download manifest. ids list or query top-N."""
        args = {'ids': ids, 'query': query, 'limit': limit, 'formats': formats}
        args.update({k: v for k, v in filters.items() if v is not None})
        return _wrap(_server.tool_batch(self._idx, args))

    def license(self, asset_id=None, license=None, title=None, author=None, source_url=None, use_case='commercial', modified=False):
        """License info + ready-to-use attribution texts (plain_ko, plain_en, html, markdown)."""
        args = {'asset_id': asset_id, 'license': license, 'title': title, 'author': author,
                'source_url': source_url, 'use_case': use_case, 'modified': modified}
        return _wrap(_server.tool_license(self._idx, {k: v for k, v in args.items() if v is not None}))

    def convert(self, input_path=None, output_format='glb', output_path=None, url=None, asset_id=None,
                input_format=None, include_mtl=True, mode='auto'):
        """Convert GLB <-> OBJ <-> STL locally (auto axis GLB Y-up <-> OBJ/STL Z-up)."""
        args = {'input_path': input_path, 'url': url, 'asset_id': asset_id, 'input_format': input_format,
                'output_format': output_format, 'output_path': output_path, 'include_mtl': include_mtl, 'mode': mode}
        return _wrap(_server.tool_convert(self._idx, {k: v for k, v in args.items() if v is not None}))

    def optimize(self, input_path=None, preset=None, target_triangles=None, ratio=None, output_format=None,
                 output_path=None, url=None, asset_id=None, keep_textures=True, mode='auto'):
        """Optimize polygons by use-case preset (mobile-game/web/vr-ar/pc-game/archviz/render/3d-printing)."""
        args = {'input_path': input_path, 'url': url, 'asset_id': asset_id, 'preset': preset,
                'target_triangles': target_triangles, 'ratio': ratio, 'output_format': output_format,
                'output_path': output_path, 'keep_textures': keep_textures, 'mode': mode}
        return _wrap(_server.tool_optimize(self._idx, {k: v for k, v in args.items() if v is not None}))

    def repair(self, input_path=None, output_format=None, output_path=None, url=None, asset_id=None, **options):
        """Diagnose & repair mesh (degenerate tris, weld, normals, winding, floor z=0, center XY)."""
        args = {'input_path': input_path, 'url': url, 'asset_id': asset_id, 'output_format': output_format, 'output_path': output_path}
        args.update(options)
        return _wrap(_server.tool_repair(self._idx, {k: v for k, v in args.items() if v is not None}))

    def generate_scene(self, prompt, preset=None, seed=None, max_assets=None, output_path=None,
                       manifest_path=None, include_glb=True, include_manifest=False, mode='auto', **options):
        """Natural language -> catalog assets + procedural environment -> real .glb scene + manifest .json."""
        args = {'prompt': prompt, 'preset': preset, 'seed': seed, 'max_assets': max_assets, 'output_path': output_path,
                'manifest_path': manifest_path, 'include_glb': include_glb, 'include_manifest': include_manifest, 'mode': mode}
        args.update(options)
        return _wrap(_server.tool_generate_scene(self._idx, {k: v for k, v in args.items() if v is not None}))

    def commands(self, commands=None, project=None, instruction=None, output_dir=None, emit_files=True, **options):
        """Open 3D Command Engine — JSON command array / project {name, commands} / natural-language instruction.

        8 ops: search, create, place, modify, optimize, build_scene, save, export.
        Example: df.commands([{"op": "build_scene", "prompt": "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루", "seed": 42},
                              {"op": "export", "format": "glb"}, {"op": "save", "name": "my-scene"}], output_dir="./out")
        """
        args = {'commands': commands, 'project': project, 'instruction': instruction, 'output_dir': output_dir, 'emit_files': emit_files}
        args.update(options)
        return _wrap(_server.tool_execute_commands(self._idx, {k: v for k, v in args.items() if v is not None}))

    # ---------- download helper ----------
    def download(self, asset_id, format='GLB', output_path=None, verify_sha256=True, timeout=180):
        """Download an asset file (or web GLB) to disk and verify SHA-256 when available. Returns dict."""
        a = self._idx['by_id'].get(asset_id)
        if not a:
            raise KeyError('asset not found: %s' % asset_id)
        fmt = format.upper()
        f = _server._find_file(a, fmt)
        if f:
            url, sha, fname = f['url'], f.get('sha256'), f.get('filename')
        elif fmt == 'GLB' and _server._a_web_glb(a):
            url, sha, fname = _server._a_web_glb(a), None, asset_id + '.glb'
        else:
            raise ValueError('format %s not available for %s (available: %s)' % (fmt, asset_id, a['formats'].get('list')))
        out_path = output_path or os.path.join(os.getcwd(), fname or (asset_id + '.' + fmt.lower()))
        if os.path.dirname(out_path):
            os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        req = urllib.request.Request(url, headers={'User-Agent': '3dfreeland-sdk/%s' % SDK_VERSION})
        h = hashlib.sha256()
        n = 0
        with urllib.request.urlopen(req, timeout=timeout) as r, open(out_path, 'wb') as fo:
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                fo.write(chunk)
                h.update(chunk)
                n += len(chunk)
        digest = h.hexdigest()
        return {'ok': True, 'asset_id': asset_id, 'format': fmt, 'path': out_path, 'bytes': n, 'sha256': digest,
                'sha256_expected': sha, 'verified': (digest == sha) if (verify_sha256 and sha) else None, 'url': url}

    # ---------- remote MCP over HTTP ----------
    @staticmethod
    def mcp_http(endpoint):
        return MCPHttpClient(endpoint)


class MCPHttpClient:
    """Minimal MCP Streamable HTTP client (JSON-RPC over POST /mcp)."""

    def __init__(self, endpoint, timeout=60):
        self.endpoint = endpoint
        self.timeout = timeout
        self._id = 0

    def _post(self, payload):
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        req = urllib.request.Request(self.endpoint, data=data, method='POST',
                                     headers={'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
                                              'MCP-Protocol-Version': _server.PROTOCOL})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            body = r.read().decode('utf-8')
        return json.loads(body) if body.strip() else None

    def initialize(self):
        self._id += 1
        resp = self._post({'jsonrpc': '2.0', 'id': self._id, 'method': 'initialize',
                           'params': {'protocolVersion': _server.PROTOCOL, 'capabilities': {}, 'clientInfo': {'name': '3dfreeland-python-sdk', 'version': SDK_VERSION}}})
        self._post({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
        return resp['result'] if resp else None

    def list_tools(self):
        self._id += 1
        return self._post({'jsonrpc': '2.0', 'id': self._id, 'method': 'tools/list'})['result']['tools']

    def call_tool(self, name, arguments=None):
        self._id += 1
        resp = self._post({'jsonrpc': '2.0', 'id': self._id, 'method': 'tools/call', 'params': {'name': name, 'arguments': arguments or {}}})
        if 'error' in resp:
            raise RuntimeError(resp['error'])
        return _wrap(resp['result'].get('structuredContent', {}))
