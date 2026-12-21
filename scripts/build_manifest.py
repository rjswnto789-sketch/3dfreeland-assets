#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build api/v1/mcp-manifest.json (v2.1.0, 9 tools) from assets.json + the MCP server tool schemas.

Usage:
  python3 scripts/build_manifest.py                       # refresh repo api/v1/mcp-manifest.json (+ llms.txt)
  python3 scripts/build_manifest.py --assets OUT/assets.json --out OUT/mcp-manifest.json --llms OUT/llms.txt
"""
import os, sys, json, hashlib, datetime, argparse, importlib.util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main'
API = RAW + '/api/v1'
PAGE = 'https://hanpan-rest-arcade.blogspot.com/p/ai-agent-asset-network.html'
REPO = 'https://github.com/rjswnto789-sketch/3dfreeland-assets'
PAGES = 'https://rjswnto789-sketch.github.io/3dfreeland-assets'


def load_server():
    p = os.path.join(ROOT, 'mcp', 'python', '3dfreeland_mcp_server.py')
    spec = importlib.util.spec_from_file_location('df_mcp_manifest', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def build(assets_path, out_path, llms_path=None):
    m = load_server()
    assets_raw = open(assets_path, 'rb').read()
    assets = json.loads(assets_raw)
    idx = {'data': assets, 'by_id': {a['id']: a for a in assets.get('assets', [])}, 'url': assets_path, 'cat_lookup': {}}
    tools = m._tools(idx)
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    n = len(assets.get('assets', []))
    sha = hashlib.sha256(assets_raw).hexdigest()
    manifest = {
        'schema_version': '2.0.0',
        'mcp_protocol_version': m.PROTOCOL,
        'name': m.SERVER_NAME,
        'display_name': m.SERVER_TITLE,
        'version': m.SERVER_VERSION,
        'generated_at': now,
        'description': ('3DFreeland 무료 3D 에셋 %d종(CC BY 4.0)을 AI 에이전트가 자연어 검색·규격 조회·바로 쓰기·일괄 다운로드하고, '
                        'GLB/OBJ/STL 변환·최적화·복구·라이선스 표기, 자연어 3D 장면 생성(에셋 자동 배치 + 절차적 환경 → .glb)까지 처리하는 MCP 서버 v%s (도구 %d종, stdio + Streamable HTTP + SSE, 의존성 0).' % (n, m.SERVER_VERSION, len(tools))),
        'homepage': PAGE,
        'repository': REPO,
        'docs': PAGES,
        'license': {'id': 'CC BY 4.0', 'url': m.CC_BY_URL, 'attribution': '3DFreeland — 최건주 (3DFreeland)', 'code_license': 'MIT'},
        'data_source': {
            'url': API + '/assets.json', 'format': 'application/json; charset=utf-8', 'bytes': len(assets_raw), 'sha256': sha,
            'asset_count': n, 'updated_at': assets.get('generated_at'), 'cors': 'access-control-allow-origin: *',
            'note': '정적 파일이며 인증이 필요 없습니다. MCP 서버는 이 파일을 읽어 tools/call 을 로컬/원격에서 처리합니다.',
        },
        'transports': {
            'stdio': {
                'runtimes': {
                    'python': {'command': 'python3', 'args': ['mcp/python/3dfreeland_mcp_server.py'], 'single_file_download': API + '/3dfreeland_mcp_server.py', 'requires': 'Python 3.9+ (표준 라이브러리만)'},
                    'node': {'command': 'node', 'args': ['mcp/node/server.mjs'], 'npx': 'npx -y github:rjswnto789-sketch/3dfreeland-assets', 'requires': 'Node 18+ (의존성 0)'},
                },
                'env': {'DF_ASSETS_URL': {'default': API + '/assets.json', 'description': '에셋 데이터 URL 또는 로컬 파일 경로'}, 'DF_OUTPUT_DIR': {'description': 'convert/optimize/repair 기본 출력 폴더'}},
                'config_examples': 'ai-configs/*  (claude-desktop, claude-code, cursor, vscode-copilot, windsurf, cline, roo-code, codex, gemini)',
            },
            'streamable_http': {
                'endpoint_local': 'http://127.0.0.1:8787/mcp',
                'start_local': ['python3 mcp/python/3dfreeland_mcp_server.py --http --port 8787', 'node mcp/node/server.mjs --http --port 8787'],
                'endpoint_worker_template': 'https://<your-worker-subdomain>.workers.dev/mcp',
                'deploy_configs': ['mcp/worker/wrangler.toml (Cloudflare Workers 무료)', 'serverless/vercel/*', 'serverless/huggingface-space/*'],
                'note': 'POST /mcp JSON-RPC 2.0. 원격(Worker) 모드의 convert/optimize/repair는 asset_id/url 입력 시 결과를 base64로 반환하거나 로컬 실행 명령을 돌려줍니다.',
            },
            'sse_legacy': {'endpoint_local': 'http://127.0.0.1:8787/sse', 'messages_endpoint': 'http://127.0.0.1:8787/messages?sessionId=...'},
        },
        'rest_api': {
            'health': '/health', 'tools': '/api/v1/tools', 'search': '/api/v1/search?q={query}&category=&license=&format=&module_spec=&usecase=&max_triangles=&limit=',
            'ready': '/api/v1/ready?q={query}&usecase=&format=', 'asset': '/api/v1/assets/{id}', 'license': '/api/v1/license/{id}',
            'batch': 'POST /api/v1/batch', 'convert': 'POST /api/v1/convert', 'optimize': 'POST /api/v1/optimize', 'repair': 'POST /api/v1/repair', 'scene': 'POST /api/v1/scene', 'commands': 'POST /api/v1/commands',
            'openapi': RAW + '/openapi/openapi.json', 'openapi_pages': PAGES + '/openapi.json',
        },
        'install': {
            'python_single_file': ['curl -fsSL -o 3dfreeland_mcp_server.py ' + API + '/3dfreeland_mcp_server.py', 'python3 3dfreeland_mcp_server.py'],
            'python_pip': ['pip install "git+https://github.com/rjswnto789-sketch/3dfreeland-assets.git#subdirectory=sdk/python"', '3dfreeland doctor'],
            'node_npx': ['npx -y github:rjswnto789-sketch/3dfreeland-assets', 'npx -y github:rjswnto789-sketch/3dfreeland-assets --http --port 8787'],
            'docker': ['docker build -f mcp/Dockerfile -t 3dfreeland-mcp .', 'docker run --rm -i 3dfreeland-mcp'],
            'sdk_python': 'sdk/python  (pip install ...#subdirectory=sdk/python · import dfreeland)',
            'sdk_js': 'sdk/js  (npm install ./sdk/js · import { Client } from "3dfreeland")',
        },
        'endpoints': {
            'assets': API + '/assets.json', 'mcp_manifest': API + '/mcp-manifest.json', 'mcp_server_python': API + '/3dfreeland_mcp_server.py',
            'openapi': RAW + '/openapi/openapi.json', 'llms_txt': RAW + '/llms.txt', 'catalog': RAW + '/catalog/assets.json',
            'sdk_python': RAW + '/sdk/python', 'sdk_js': RAW + '/sdk/js', 'ai_configs': RAW + '/ai-configs', 'examples': RAW + '/examples',
            'scene_generator': RAW + '/scene_generator/scene_generator.py', 'scene_engine_js': RAW + '/scene_generator/scene_generator.mjs',
            'scene_pack': RAW + '/scene_generator/pack/pack.json', 'scene_page': 'https://hanpan-rest-arcade.blogspot.com/p/ai-scene-generator.html',
            'command_engine_js': RAW + '/command_engine/command_engine.mjs', 'command_engine_py': RAW + '/command_engine/command_engine.py',
            'command_engine_examples': RAW + '/examples/command_engine', 'command_engine_page': 'https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html',
            'live_api': 'https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/api/assets',
        },
        'tools': tools,
        'resources': [
            {'uri': '3dfreeland://api/v1/assets.json', 'name': '3DFreeland assets.json', 'description': '에셋 %d종 전체 메타데이터' % n, 'mimeType': 'application/json', 'url': API + '/assets.json'},
            {'uri': '3dfreeland://mcp-manifest.json', 'name': '3DFreeland MCP manifest', 'description': '도구 정의·전송·설치 안내', 'mimeType': 'application/json', 'url': API + '/mcp-manifest.json'},
        ],
        'prompts': m.PROMPTS,
        'implementation_notes': {
            'search_synonyms': '한국어↔영어 동의어 사전 + 어미 제거 + difflib 철자 교정(did_you_mean) + 필터 완화 대체 제안(suggestions).',
            'geometry_engine': '의존성 0 자체 엔진: GLB/OBJ/STL 파서·라이터, 버텍스 클러스터링 디시메이션(연속 격자 해상도 탐색), UV 심 보존 용접, 노멀·감김·바닥 z=0 진단/복구, GLB 텍스처·재질 보존.',
            'quality_score_components': assets.get('quality_score_method'),
            'presets': {k: v for k, v in m.PRESETS.items()},
            'module_specs': m.MODULE_SPECS,
            'command_engine': 'Open 3D Command Engine — 구조화된 명령 8종(search·create·place·modify·optimize·build_scene·save·export) + 자연어. Python(command_engine/command_engine.py)과 JS(command_engine/command_engine.mjs: Node·브라우저·Worker) 트윈, 브라우저 실행기 /p/ai-3d-command-engine.html (URL 파라미터·postMessage·JSON 실행기), MCP 도구 execute_3d_commands. 공개 등록은 미리보기+명시적 동의(consent.agreed=true) 시에만 제출 JSON 생성(자동 게시 없음).',
            'scene_generator': '자연어 → 프리셋 6종 + 자유 키워드 파싱 → api/v1/assets.json 카탈로그 검색·선정 → 실측 치수 기반 충돌 회피 배치(바닥 y=0) → 절차적 지형·도로·담장·강·플랫폼·방 → 실제 GLB(glTF 2.0)+배치 매니페스트. Python 엔진과 JS 트윈(scene_generator.mjs)은 동일 결과(패리티 테스트), 브라우저 페이지에서 Three.js 미리보기·GLB 내보내기. scene LOD 팩 112종(GitHub raw, CORS 공개) 사용.',
            'usecase_ids': [u['id'] for u in assets.get('usecases', [])],
            'category_ids': [c['id'] for c in assets.get('categories', [])],
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, separators=(',', ':'))
    print('mcp-manifest.json v%s bytes %d tools %d' % (m.SERVER_VERSION, os.path.getsize(out_path), len(tools)))

    if llms_path and os.path.exists(llms_path):
        text = open(llms_path, encoding='utf-8').read()
        lines = text.split('\n')
        out = []
        skip_mcp = False
        inserted = False
        for ln in lines:
            if ln.startswith('- [openapi.json](') or ln.startswith('- [SDK]') or ln.startswith('- [AI 연결 설정](') or ln.startswith('- [AI 장면 생성기](') or ln.startswith('- [Open 3D Command Engine]('):
                continue  # idempotent: these lines are re-inserted after the server line below
            if ln.startswith('## MCP 도구'):
                skip_mcp = True
                out.append(ln)
                out.append('- `search_3d_assets` — 한/영 자연어 검색 + 카테고리·라이선스·포맷·모듈규격 필터 + 실패 시 유사 대체 제안 (저토큰)')
                out.append('- `get_3d_asset` — id로 상세 메타·규격(축·원점·치수)·라이선스·파일별 직링크·SHA-256')
                out.append('- `get_ready_to_use_asset` — 검색→최적 포맷→직링크→three.js/Blender/trimesh 사용 스니펫→출처 표기 1회 반환')
                out.append('- `batch_get_3d_assets` — 여러 에셋 일괄 조회·다운로드 매니페스트(SHA-256, 총 용량)')
                out.append('- `convert_3d_model` — GLB↔OBJ↔STL 실제 변환 (Y-up↔Z-up 자동, MTL 동반)')
                out.append('- `optimize_3d_model` — 용도별 프리셋(mobile-game/web/vr-ar/pc-game/archviz/render/3d-printing) 폴리곤 최적화, GLB 텍스처 보존')
                out.append('- `repair_3d_model` — 퇴화 삼각형·중복 버텍스·노멀·감김·바닥 z=0 진단·복구')
                out.append('- `check_3d_license` — CC BY 4.0 상업 이용 판정 + plain/HTML/Markdown 출처 표기 자동 생성')
                out.append('- `generate_3d_scene` — 자연어 한 줄 → 프리셋 6종(중세 마을·미래 도시·좀비 생존게임 맵·우주정거장·숲과 강·아파트 내부)+자유 키워드 → 카탈로그 에셋 자동 배치 + 절차적 환경 → 실제 .glb + 배치 매니페스트 .json')
                out.append('- `execute_3d_commands` — Open 3D Command Engine: 외부 AI가 JSON 명령 8종(search·create·place·modify·optimize·build_scene·save·export) 또는 자연어로 3D 엔진 직접 조작 → 실제 GLB/OBJ/STL + .freeland (동의 기반 공개 등록 JSON은 consent.agreed=true일 때만)')
                out.append('')
                out.append('MCP 서버 (도구 %d종, 의존성 0):' % len(tools))
                out.append('- Python 단일 파일: `curl -fsSL -o 3dfreeland_mcp_server.py ' + API + '/3dfreeland_mcp_server.py && python3 3dfreeland_mcp_server.py` (stdio) · `--http --port 8787` (Streamable HTTP `/mcp`, SSE `/sse`, REST `/api/v1/*`)')
                out.append('- Node: `npx -y github:rjswnto789-sketch/3dfreeland-assets` (stdio) · `--http --port 8787`')
                out.append('- pip: `pip install "git+https://github.com/rjswnto789-sketch/3dfreeland-assets.git#subdirectory=sdk/python"` → `3dfreeland` CLI / `from dfreeland import Client`')
                out.append('- Claude Desktop 예: `' + json.dumps({'mcpServers': {'3dfreeland-assets': {'command': 'python3', 'args': ['/절대경로/3dfreeland_mcp_server.py']}}}, ensure_ascii=False) + '`')
                out.append('- 다른 AI 설정 파일: `' + RAW + '/ai-configs` · OpenAPI 3.1: `' + RAW + '/openapi/openapi.json` · 설치 문서: `' + PAGES + '/`')
                out.append('')
                continue
            if skip_mcp:
                if ln.startswith('## '):
                    skip_mcp = False
                else:
                    continue
            if ln.startswith('- [mcp-manifest.json]('):
                out.append('- [mcp-manifest.json](' + API + '/mcp-manifest.json): MCP 도구 정의 %d종 — `search_3d_assets`, `get_3d_asset`, `get_ready_to_use_asset`, `batch_get_3d_assets`, `convert_3d_model`, `optimize_3d_model`, `repair_3d_model`, `check_3d_license`, `generate_3d_scene`, `execute_3d_commands` + 전송(stdio·Streamable HTTP·SSE)·설치 안내' % len(tools))
                continue
            if ln.startswith('- [3dfreeland_mcp_server.py]('):
                out.append('- [3dfreeland_mcp_server.py](' + API + '/3dfreeland_mcp_server.py): 위 %d개 도구를 구현한 MCP 서버 v%s (Python 3.9+ 표준 라이브러리만, stdio + `--http` Streamable HTTP/SSE/REST)' % (len(tools), m.SERVER_VERSION))
                out.append('- [AI 장면 생성기](' + RAW + '/scene_generator): 자연어 → 카탈로그 에셋 자동 배치 + 절차적 환경 → 실제 .glb 엔진(Python·JS) · 브라우저 페이지 https://hanpan-rest-arcade.blogspot.com/p/ai-scene-generator.html')
                out.append('- [Open 3D Command Engine](' + RAW + '/command_engine): 명령 8종(search·create·place·modify·optimize·build_scene·save·export) JS·Python 엔진 · 예제 ' + RAW + '/examples/command_engine · 브라우저 JSON 실행기 https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html · MCP 도구 execute_3d_commands')
                if not inserted:
                    inserted = True
                    out.append('- [openapi.json](' + RAW + '/openapi/openapi.json): OpenAPI 3.1.0 명세 (ChatGPT Custom GPT Actions·REST 클라이언트용)')
                    out.append('- [SDK] Python `sdk/python` (`from dfreeland import Client`) · JavaScript/TypeScript `sdk/js` (`import { Client } from "3dfreeland"`) — 검색·바로쓰기·다운로드·변환·최적화·복구 내장')
                    out.append('- [AI 연결 설정](' + RAW + '/ai-configs): Claude Desktop/Code, Cursor, VS Code Copilot, Windsurf, Cline, Roo Code, Codex, Gemini, ChatGPT 설정 파일')
                continue
            out.append(ln)
        with open(llms_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(out))
        print('llms.txt updated', os.path.getsize(llms_path), 'bytes')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--assets', default=os.path.join(ROOT, 'api', 'v1', 'assets.json'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'api', 'v1', 'mcp-manifest.json'))
    ap.add_argument('--llms', default=os.path.join(ROOT, 'llms.txt'))
    a = ap.parse_args()
    build(a.assets, a.out, a.llms)
