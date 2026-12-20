# 3DFreeland MCP — 글로벌 AI 서비스 연결 설정 모음

3DFreeland MCP 서버(`3dfreeland-assets` v2.0.0, 도구 8종)를 ChatGPT·Claude·Gemini·Cursor·Codex·GitHub Copilot·Windsurf·Cline·Roo Code에 연결하는 설정 파일입니다.
**모든 설정은 무료**이며 API 키·로그인이 필요 없습니다 (원격 HTTP 배포는 본인 무료 Cloudflare 계정 필요).

## 0. 먼저 서버 준비 (택 1)

| 방법 | 명령 | 비고 |
| --- | --- | --- |
| Python 단일 파일 (추천) | `curl -fsSL -o 3dfreeland_mcp_server.py https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/3dfreeland_mcp_server.py` | Python 3.9+, 추가 패키지 0, stdio + HTTP |
| Node (npx) | `npx -y github:rjswnto789-sketch/3dfreeland-assets` | Node 18+, 추가 패키지 0 |
| pip | `pip install "git+https://github.com/rjswnto789-sketch/3dfreeland-assets.git#subdirectory=sdk/python"` → `3dfreeland` CLI | `from dfreeland import Client` SDK 포함 |
| 로컬 HTTP 서버 | `python3 3dfreeland_mcp_server.py --http --port 8787` | `POST http://127.0.0.1:8787/mcp` (Streamable HTTP), `/sse` (legacy SSE), `/api/v1/*` (REST) |
| 무료 원격 HTTP (Cloudflare Workers) | `npx wrangler login && npx wrangler deploy --config mcp/worker/wrangler.toml` | `https://3dfreeland-mcp.<subdomain>.workers.dev/mcp` — ChatGPT Actions·원격 클라이언트용 |

> 아래 JSON에서 `/absolute/path/to/3dfreeland_mcp_server.py`를 실제 절대경로로 바꾸세요 (Windows는 `python` 또는 `py` 명령 + `C:\\path\\...`). Node를 쓸 때는 `"command": "npx", "args": ["-y", "github:rjswnto789-sketch/3dfreeland-assets"]`로 바꿔도 됩니다.

---

## 1. 서비스별 설정 파일 위치

| AI 서비스 | 설정 파일 | 이 저장소 파일 | 비고 |
| --- | --- | --- | --- |
| **Claude Desktop** | macOS `~/Library/Application Support/Claude/claude_desktop_config.json` · Windows `%APPDATA%\Claude\claude_desktop_config.json` · Linux `~/.config/Claude/claude_desktop_config.json` | [`claude-desktop/claude_desktop_config.json`](claude-desktop/claude_desktop_config.json) | 저장 후 Claude 완전 종료→재시작. 도구 아이콘에 8개 도구 표시 |
| **Claude Code** | 프로젝트 `.mcp.json` 또는 `~/.claude.json` | [`claude-code/.mcp.json`](claude-code/.mcp.json) | CLI 한 줄: `claude mcp add 3dfreeland-assets -- npx -y github:rjswnto789-sketch/3dfreeland-assets` |
| **Cursor** | 프로젝트 `.cursor/mcp.json` · 전역 `~/.cursor/mcp.json` | [`cursor/mcp.json`](cursor/mcp.json) | Settings → MCP → Add server로 붙여넣어도 됨 |
| **GitHub Copilot (VS Code)** | 프로젝트 `.vscode/mcp.json` | [`vscode-copilot/.vscode/mcp.json`](vscode-copilot/.vscode/mcp.json) | Copilot Chat → Agent mode → Tools에서 서버 시작 |
| **Windsurf** | `~/.codeium/windsurf/mcp_config.json` | [`windsurf/mcp_config.json`](windsurf/mcp_config.json) | Settings → Cascade → MCP servers → Refresh |
| **Cline (VS Code 확장)** | 확장 → MCP Servers → Installed → Configure (`cline_mcp_settings.json`) | [`cline/cline_mcp_settings.json`](cline/cline_mcp_settings.json) | `autoApprove`에 도구 이름 추가 가능 |
| **Roo Code** | 확장 → MCP Servers → Edit MCP Settings (`mcp_settings.json`) | [`roo-code/roo_mcp_settings.json`](roo-code/roo_mcp_settings.json) | `alwaysAllow` 목록 사용 |
| **Codex CLI** | `~/.codex/config.toml` | [`codex/config.toml`](codex/config.toml) | TOML 테이블 `[mcp_servers."3dfreeland-assets"]` |
| **Gemini CLI** | `~/.gemini/settings.json` | [`gemini/settings.json`](gemini/settings.json) | `mcpServers` 항목. Gemini Web 앱은 아직 외부 MCP 직접 연결이 제한적이라 SDK/함수호출용 OpenAPI·REST를 사용하세요 |
| **ChatGPT (Custom GPT)** | Explore GPTs → Create → Configure → Actions | [`chatgpt/README.md`](chatgpt/README.md) | OpenAPI 3.1: [`../openapi/openapi.json`](../openapi/openapi.json) + 원격 Worker URL |
| **원격 HTTP 클라이언트** | Streamable HTTP `POST /mcp` | [`remote-http/`](remote-http/) | Cursor·VS Code 등 `"type": "http", "url": ".../mcp"` |
| **로컬 HTTP 클라이언트** | `http://127.0.0.1:8787/mcp` | [`remote-http/local-http-mcp.json`](remote-http/local-http-mcp.json) | `--http --port 8787` 실행 후 |

---

## 2. 연결 확인

```bash
# Python 단일 파일 자가 진단
python3 3dfreeland_mcp_server.py doctor

# 도구 8종이 보이는지 (stdio JSON-RPC)
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python3 3dfreeland_mcp_server.py | python3 -c "import json,sys; [print(len(json.loads(l)['result']['tools']), 'tools') for l in sys.stdin if '"id":2' in l]"

# HTTP 서버 상태
curl -s http://127.0.0.1:8787/health
curl -s "http://127.0.0.1:8787/api/v1/search?q=%EC%86%8C%ED%8C%8C&limit=1" | head -c 400

# Node (npx) 도구 목록
npx -y github:rjswnto789-sketch/3dfreeland-assets doctor
```

## 3. 에이전트에게 알려줄 사용 규칙 (Instructions 예시)

```
3DFreeland 무료 3D 에셋(274종, CC BY 4.0)이 연결되어 있다.
- 검색: search_3d_assets(query="...", category?, license?, format?, module_spec?, usecase?, max_triangles?)
- 한 번에 받기: get_ready_to_use_asset(query="...", usecase="web|blender|unity|3d-printing|...") → download_url + 사용 스니펫 + 출처 표기
- 여러 개: batch_get_3d_assets(ids=[...], formats=["GLB","STL"]) → 다운로드 매니페스트
- 변환/최적화/복구: convert_3d_model / optimize_3d_model / repair_3d_model (GLB↔OBJ↔STL, 프리셋, 진단)
- 게시·판매 전: check_3d_license(asset_id=..., modified=true|false)로 출처 표기 문구를 붙이고, commercial=false 에셋은 비상업 경고를 남긴다.
- 검색 결과 fallback=true면 results가 아니라 suggestions(대체 모델)라는 점을 사용자에게 알린다.
```

## 4. 도구 한눈에 보기

| # | 도구 | 하는 일 |
| --- | --- | --- |
| 1 | `search_3d_assets` | 한/영 자연어 + 카테고리·라이선스·포맷·모듈 규격·삼각형 상한 필터, 실패 시 유사 대체 제안 |
| 2 | `get_3d_asset` | 상세 메타·규격(치수·축·원점·삼각형·텍스처)·라이선스·파일별 직링크·SHA-256 |
| 3 | `get_ready_to_use_asset` | 검색→최적 포맷→직링크→three.js/Blender/trimesh 스니펫→출처 표기 (1회) |
| 4 | `batch_get_3d_assets` | 여러 에셋 일괄 조회 + 다운로드 매니페스트 |
| 5 | `convert_3d_model` | GLB↔OBJ↔STL 실제 변환 (Y-up↔Z-up 자동, MTL 동반) |
| 6 | `optimize_3d_model` | 용도별 프리셋 폴리곤 최적화 (GLB 텍스처 보존) |
| 7 | `repair_3d_model` | 퇴화 삼각형·중복 버텍스·노멀·감김·바닥 z=0 진단·복구 |
| 8 | `check_3d_license` | 라이선스 판정 + plain/HTML/Markdown/짧은 크레딧 자동 생성 |
