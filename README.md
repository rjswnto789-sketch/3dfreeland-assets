# 3DFreeland Assets — 무료 3D 에셋 원본 배포소

[3DFreeland](https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site)에서 공개하는 **무료 3D 에셋의 원본 고밀도 패키지**를 GitHub Releases로 배포하고, 메타데이터·SHA-256·다운로드 직링크를 한 곳에 정리한 카탈로그 저장소입니다.

- **라이선스**: 모든 에셋 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (출처 표시 시 상업 이용·재배포·개작 가능) — [`LICENSE`](LICENSE) · [`LICENSE-ASSETS.md`](LICENSE-ASSETS.md)
- **MCP 서버·SDK**: [`mcp/`](mcp) · [`sdk/`](sdk) · [`openapi/openapi.json`](openapi/openapi.json) — 코드 라이선스 MIT ([`LICENSE-CODE`](LICENSE-CODE))
- **제작·저작자**: 최건주 (3DFreeland)
- **원본 품질**: 웹 미리보기용으로 폴리곤이나 텍스처를 낮추지 않습니다. Release에는 원본 고밀도 지오메트리와 2K PBR 텍스처를 그대로 담습니다.

---

## 1. 에셋 카탈로그 구조

```
catalog/
  assets.json          # 에셋 메타데이터 · SHA-256 · Release 직링크 인덱스
  previews/            # 에셋 대표 미리보기 (WebP)
  thumbs-jpg/          # WebP를 못 읽는 클라이언트(Unity)용 JPEG 썸네일 <id>.jpg (560px · 80%)
README.md
LICENSE
```

### `catalog/assets.json`

| 필드 | 설명 |
| --- | --- |
| `schema_version` | 카탈로그 스키마 버전 (현재 `1`) |
| `repo` / `download_url_template` | 저장소 URL과 직링크 템플릿 `.../releases/download/{tag}/{filename}` |
| `release_tag_convention` | Release 태그 규칙 `{category}-{NN:02d}-{id}` (예: `furniture-01-modern-fabric-3seat-sofa`) |
| `assets[]` | 에셋 목록 (아래 필드) |
| `assets[].id` | 에셋 고유 ID (사이트 `/model/{id}` 와 동일) |
| `assets[].name` | `{ "ko": …, "en": … }` |
| `assets[].category` / `category_ko` | 영문 분류 키 / 한글 분류명 |
| `assets[].license`, `author`, `source_page` | 라이선스 · 저작자 · 3DFreeland 작품 페이지 |
| `assets[].specs` | 삼각형 수, 오브젝트·재질 수, 크기(mm), 단위, 텍스처 해상도·세트 |
| `assets[].release` | `{ tag, url, title, published_at }` |
| `assets[].formats` | 포함된 포맷 목록 (`GLB`, `GLTF`, `BLEND`, `FBX`, `OBJ`, `MTL`, `STL`, `TEXTURE_2K`, `COMPLETE`) |
| `assets[].files[]` | 배포 파일별 `filename`, `format`, `url`, `size`, `sha256`, `description`, `verified` |
| `assets[].downloads` | 포맷별로 묶은 같은 파일 목록 (편의용) |

모든 파일에는 업로드 후 **비로그인 `curl -fsSLI` 직링크 검증 결과**(`verified.http`, `verified.final_url`, `verified.checked_at`)가 기록됩니다.

---

## 2. 다운로드 방법

### 방법 A — Release 페이지에서 내려받기

각 에셋의 Release 태그 페이지에서 파일을 클릭하면 됩니다.

- Release 목록: <https://github.com/rjswnto789-sketch/3dfreeland-assets/releases>
- 예: 모던 패브릭 3인용 소파 → <https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/furniture-01-modern-fabric-3seat-sofa>

### 방법 B — 직링크로 바로 받기

```
https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/download/<tag>/<filename>
```

```bash
# 예: 1번 소파 GLB (원본 141,008 삼각형 + 2K PBR 내장)
curl -fsSL -O https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/download/furniture-01-modern-fabric-3seat-sofa/furniture-01-modern-fabric-3seat-sofa.glb

# 예: 통합 키트(모든 포맷 + 텍스처)
curl -fsSL -O https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/download/furniture-01-modern-fabric-3seat-sofa/furniture-01-modern-fabric-3seat-sofa_complete.zip
```

로그인 없이 누구나 받을 수 있습니다. 정확한 파일명·크기·SHA-256은 [`catalog/assets.json`](catalog/assets.json)을 보세요.

### 방법 C — 카탈로그에서 찾기

```bash
curl -fsSL https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/catalog/assets.json \
  | python3 -c "import json,sys; d=json.load(sys.stdin); [print(a['id'], a['release']['tag'], len(a['files'])) for a in d['assets']]"
```

### 받은 파일 검증

```bash
sha256sum -c SHA256SUMS.txt        # 통합 키트 안에 포함
# 또는 catalog/assets.json 의 files[].sha256 과 비교
```

---

## 3. 포함 포맷과 사용법

| 포맷 | 파일 | 쓰는 곳 |
| --- | --- | --- |
| **GLB** | `<id>.glb` | 단일 파일. 원본 지오메트리 + 2K JPEG PBR(BaseColor·Normal·Roughness) 내장. 웹 뷰어·Blender·Unity·UE 임포트 |
| **GLTF** | `<id>_gltf.zip` | glTF 2.0 separate: `model.gltf` + `model.bin` + 2K PBR 텍스처 25장 |
| **BLEND** | `<id>.blend` | Blender 5.0. 2K 텍스처 내장(자체 완결), 원본 지오메트리 |
| **FBX** | `<id>.fbx` | 3ds Max · Maya · Unity · UE. 텍스처는 이름 참조 → 텍스처 ZIP을 같은 폴더에 |
| **OBJ** | `<id>.obj` + `<id>.mtl` | SketchUp · Rhino · 범용. 삼각화·UV·노멀 포함, 텍스처는 같은 폴더에 |
| **STL** | `<id>.stl` | 3D 프린트·기하 전용 (UV·재질 없음) |
| **2K 텍스처** | `<id>_textures_2k.zip` | PBR 25장: `<세트>_alb/nrm/rgh` 2048 px + `_met/_ao` 1024 px |
| **통합 키트** | `<id>_complete.zip` | 모든 포맷 + 텍스처 + 문서를 한 폴더에 평평하게 담은 패키지 |

- 단위: **미터** (1 unit = 1 m, glTF Y-up, 바닥 min y = 0)
- 텍스처 세트는 에셋마다 다르며 `specs.texture_sets` 에 적혀 있습니다.
- `.gltf` / `.obj`(+`.mtl`) / `.fbx` 는 텍스처를 **파일 이름**으로 찾으므로 텍스처 ZIP을 같은 폴더에 풀어 두세요.

---

## 4. 에셋 목록

| # | 분류 | 에셋 | 삼각형 | 텍스처 | Release |
| --- | --- | --- | ---: | --- | --- |
| 1 | 가구 | 모던 패브릭 3인용 소파 (Modern Oatmeal Boucle 3-Seater Sofa) | 141,008 | 2K PBR (5세트) | [furniture-01-modern-fabric-3seat-sofa](https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/furniture-01-modern-fabric-3seat-sofa) |

새 에셋은 `catalog/assets.json`의 `assets[]`에 추가되고, 분류별로 `furniture-01…`, `furniture-02…` 처럼 번호가 이어집니다.

---

## 5. 배포 자동화 (대기열 · 워커)

3DFreeland 작업실의 `downloads/3dfreeland_queue/` 에서 **제작과 업로드를 분리**한 대기열로 관리합니다.

- `queue.json` — 에셋별 상태(`pending_build → ready_to_upload → uploading → published | failed`), 파일 목록, SHA-256, 업로드 이력
- `upload_worker.py` — Release 생성, SHA-256 중복 방지(이미 같은 해시가 Release에 있으면 건너뜀), 실패 시 지수 백오프 재시도(최대 5회), 부분 재개, 업로드 후 비로그인 `curl -fsSLI` 직링크 검증, `catalog/assets.json` 갱신·커밋·푸시까지 수행

```bash
python3 upload_worker.py status                    # 대기열 현황
python3 upload_worker.py run                       # 대기 중인 모든 에셋 빌드→업로드→검증→카탈로그
python3 upload_worker.py run --id <asset-id>       # 특정 에셋만
python3 upload_worker.py verify --tag <release-tag> # 직링크만 다시 검증
```

---

## 6. 라이선스 · 출처 표시

```
"모던 패브릭 3인용 소파" by 최건주 (3DFreeland) — CC BY 4.0
https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/model/modern-fabric-3seat-sofa
```

자세한 내용은 [`LICENSE`](LICENSE)를 보세요.

---

---

## 7. MCP 서버 · SDK · AI 연결 (v2.2.0)

[![3DFreeland MCP server on Glama](https://glama.ai/mcp/servers/rjswnto789-sketch/3dfreeland-assets/badges/score.svg)](https://glama.ai/mcp/servers/rjswnto789-sketch/3dfreeland-assets)

3DFreeland 무료 3D 에셋 404종을 AI 에이전트가 **검색 → 바로 사용 → 일괄 다운로드 → 포맷 변환 → 최적화 → 복구 → 라이선스 표기**까지 처리하도록 만든 의존성 0 MCP 서버와 SDK입니다. 모든 다운로드 URL은 로그인 없이 열립니다.

- Glama MCP 서버 목록: <https://glama.ai/mcp/servers/rjswnto789-sketch/3dfreeland-assets> — 도구 목록·품질 점수를 브라우저에서 확인하고 [MCP Inspector](https://glama.ai/mcp/inspector)로 온라인 테스트할 수 있습니다.

### 7.1 MCP 도구 10종

| # | 도구 | 설명 |
| --- | --- | --- |
| 1 | `search_3d_assets` | 한/영 자연어 검색 + 카테고리·라이선스·포맷·모듈 규격(`web`·`threejs`·`unity`·`unreal`·`godot`·`blender`·`archviz`·`mobile`·`vr`·`3d-printing`·`pbr-2k`·`rigged`)·삼각형 상한(`5만 트라이 이하` 자동 인식) 필터. 검색 실패 시 철자 교정(`did_you_mean`)과 유사 대체 모델(`suggestions`)을 자동 제안. 저토큰 간결 응답 |
| 2 | `get_3d_asset` | 상세 메타·규격(치수 m, 축·원점, 삼각형·정점·메시·재질, 2K PBR 텍스처)·라이선스·Release 파일별 직링크·SHA-256·미리보기·출처 표기 |
| 3 | `get_ready_to_use_asset` | 검색 → 최적 포맷 선택 → 직접 다운로드 URL → three.js·Blender·trimesh·curl 사용 스니펫 → CC BY 4.0 출처 표기를 **1회 호출**로 |
| 4 | `batch_get_3d_assets` | 여러 id(또는 query 상위 N개) 일괄 조회 + 다운로드 매니페스트(파일 수·총 바이트·SHA-256) |
| 5 | `convert_3d_model` | GLB↔OBJ↔STL 실제 변환 (GLB Y-up ↔ OBJ/STL Z-up 자동, OBJ는 MTL 동반). 로컬 파일·URL·`asset_id` 입력 |
| 6 | `optimize_3d_model` | 용도별 프리셋(`mobile-game` 1.5만 · `web` 3만 · `vr-ar` 4.5만 · `pc-game` 8만 · `archviz` 50퍼센트 · `render` 70퍼센트 · `3d-printing` 용접만) 또는 `ratio`/`target_triangles`. 버텍스 클러스터링 디시메이션 + 연속 격자 해상도 탐색, **GLB 재질·텍스처 이미지 보존** |
| 7 | `repair_3d_model` | 진단(삼각형·정점·z_min·watertight·경계/비매니폴드 엣지·퇴화 삼각형·노멀·감김)과 복구(퇴화 제거·UV 심 보존 용접·누락/0벡터 노멀 재계산·감김 보정·바닥 z=0·XY 정렬) |
| 8 | `check_3d_license` | CC BY 4.0 상업 이용·재배포·개작 판정, 의무·금지 사항, plain/HTML/Markdown/짧은 크레딧·개작 고지 문구 자동 생성. 비상업 에셋 경고 |
| 9 | `generate_3d_scene` | 자연어 한 줄 → 프리셋 6종(중세 마을·미래 도시·좀비 생존게임 맵·우주정거장·숲과 강·실사형 아파트 내부)+자유 키워드 → 카탈로그 에셋 자동 검색·선정 → 실측 치수 기반 충돌 회피 배치(바닥 y=0) + 절차적 지형·도로·담장·강·플랫폼·방 → **실제 `.glb` + 배치 매니페스트 `.json`** 저장 |
| 10 | `execute_3d_commands` | **Open 3D Command Engine** — 외부 AI가 구조화된 명령 8종(`search`·`create`·`place`·`modify`·`optimize`·`build_scene`·`save`·`export`) 또는 자연어(`instruction`)로 실제 3D 엔진을 직접 조작: 카탈로그 검색·기본 도형 7종/에셋 생성·충돌 회피 자동 배치·위치/회전/스케일/재질(color·metalness·roughness·opacity·emissive) 수정·장면 전체 기준 삼각형 최적화·자연어 장면·`.freeland` 저장(+Git 커밋 페이로드)·GLB/OBJ/STL 내보내기. 공개 등록 JSON은 **미리보기 + 명시적 동의(`consent.agreed=true`)일 때만** 생성(자동 게시 없음) |

### 7.2 실행 방법 (Python / Node / Docker)

```bash
# Python 단일 파일 · stdio (추가 패키지 0, Python 3.9+)
curl -fsSL -o 3dfreeland_mcp_server.py https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/3dfreeland_mcp_server.py
python3 3dfreeland_mcp_server.py                      # stdio MCP
python3 3dfreeland_mcp_server.py --http --port 8787   # Streamable HTTP POST /mcp + SSE /sse + REST /api/v1/*

# Node 18+ (의존성 0) — npx로 바로 실행
npx -y github:rjswnto789-sketch/3dfreeland-assets
npx -y github:rjswnto789-sketch/3dfreeland-assets --http --port 8787

# pip SDK + CLI
pip install "git+https://github.com/rjswnto789-sketch/3dfreeland-assets.git#subdirectory=sdk/python"
3dfreeland search "모바일 게임 주방 가전 5만 트라이 이하"
3dfreeland ready "웹 three.js에 넣을 소파" --usecase web
3dfreeland repair model.glb -o model_fixed.glb

# Docker
docker build -f mcp/Dockerfile -t 3dfreeland-mcp .
docker run --rm -i 3dfreeland-mcp                              # stdio
docker run --rm -p 8787:8787 3dfreeland-mcp --http --host 0.0.0.0 --port 8787
```

### 7.3 저장소 구성

| 경로 | 내용 |
| --- | --- |
| [`mcp/python/3dfreeland_mcp_server.py`](mcp/python/3dfreeland_mcp_server.py) | MCP 서버 v2 원본 (Python 표준 라이브러리만, stdio + `--http` Streamable HTTP/SSE/REST + CLI) |
| [`mcp/node/server.mjs`](mcp/node/server.mjs) | Node MCP 서버 (stdio + HTTP/SSE/REST, 의존성 0) |
| [`mcp/worker/`](mcp/worker) | Cloudflare Workers 무료 원격 MCP (Streamable HTTP `/mcp`, REST, OpenAPI) |
| [`sdk/python/`](sdk/python) | Python SDK `dfreeland` (`Client.search/get/ready/batch/license/convert/optimize/repair/download`, `3dfreeland` CLI) |
| [`sdk/js/`](sdk/js) | JavaScript/TypeScript SDK `3dfreeland` (`index.mjs`, `index.d.ts`, `geometry.mjs`, `cli.mjs`) |
| [`openapi/openapi.json`](openapi/openapi.json) | OpenAPI 3.1.0 (REST + `/mcp`, ChatGPT Custom GPT Actions용) |
| [`ai-configs/`](ai-configs) | Claude Desktop/Code, Cursor, VS Code Copilot, Windsurf, Cline, Roo Code, Codex, Gemini, ChatGPT, 원격 HTTP 설정 + 설치 가이드 |
| [`examples/`](examples) | Python/JS 퀵스타트, three.js 뷰어, Blender 임포트 스크립트 |
| [`serverless/`](serverless) | Vercel Edge · HuggingFace Docker Space 무료 배포 구성 |
| [`docs/`](docs) | GitHub Pages 문서 — <https://rjswnto789-sketch.github.io/3dfreeland-assets/> |
| [`scripts/`](scripts) | `sync_core.py` (단일 원본 동기화) · `build_manifest.py` · `build_openapi.py` |
| [`scene_generator/`](scene_generator) | AI 장면 생성 엔진 (Python `scene_generator.py` + JS 트윈 `scene_generator.mjs`, 패리티 테스트) · 브라우저 씬 LOD 팩 112종 · [README](scene_generator/README.md) |
| [`api/v1/mcp-manifest.json`](api/v1/mcp-manifest.json) | 도구 9종 JSON Schema + 전송·설치·엔드포인트 매니페스트 |
| [`llms.txt`](llms.txt) | AI 에이전트·크롤러용 안내 |

### 7.4 빠른 사용 (SDK)

```python
from dfreeland import Client            # pip install ...#subdirectory=sdk/python
df = Client()                           # GitHub raw assets.json (또는 DF_ASSETS_URL 로컬 경로)
hit = df.search("모바일 게임 주방 가전 5만 트라이 이하 CC BY", limit=3)
ready = df.ready("웹 three.js에 넣을 소파", usecase="web")
print(ready.download_url, ready.usage_snippets["threejs"])
fixed = df.repair("model.glb", output_path="model_fixed.glb")
```

```js
import { Client } from './sdk/js/index.mjs';   // Node 18+
const df = new Client();
const ready = await df.ready('웹 three.js에 넣을 소파', { usecase: 'web' });
const opt = await df.optimize('model.glb', { preset: 'web', output_path: 'model_web.glb' });
```

### 7.5 무료 원격 호스팅

로컬 stdio/HTTP 서버는 로그인 없이 바로 동작합니다. 공개 URL이 필요할 때는 모두 무료인 아래 구성을 제공합니다 (배포는 각 서비스 계정 로그인만 필요).

- Cloudflare Workers: `npx wrangler login && npx wrangler deploy --config mcp/worker/wrangler.toml` → `https://3dfreeland-mcp.<subdomain>.workers.dev/mcp`
- Vercel Edge: `cd serverless/vercel && npx vercel login && npx vercel --prod`
- HuggingFace Docker Space: `serverless/huggingface-space/README.md`
- GitHub Pages(정적 문서·OpenAPI): `/docs` — 배포됨

### 7.6 라이선스

- 3D 에셋: CC BY 4.0 — [`LICENSE`](LICENSE) · [`LICENSE-ASSETS.md`](LICENSE-ASSETS.md) (비상업 특수 라이선스 에셋 포함 안내)
- MCP 서버·SDK·문서 코드: MIT — [`LICENSE-CODE`](LICENSE-CODE)
- 출처 표기는 `check_3d_license(asset_id=...)` 또는 `df.license(asset_id)`가 생성한 문구를 그대로 쓰면 됩니다.

---

### 7.7 AI 장면 생성기 — `generate_3d_scene`

자연어 한 줄로 3DFreeland 카탈로그 에셋과 절차적 환경을 조합한 **진짜 `.glb` 장면**을 만듭니다 (외부 유료 AI API 없음, 비용 0원).

```bash
python3 3dfreeland_mcp_server.py scene "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루" --seed 42 -o scene.glb
# → scene.glb (glTF 2.0, 카탈로그 에셋 포함) + scene.manifest.json (배치 좌표·회전·역할·치수·라이선스)

curl -X POST http://127.0.0.1:8787/api/v1/scene -H 'Content-Type: application/json' \
  -d '{"prompt":"우주정거장, 동력 코어와 에어록","preset":"space-station"}'
```

- **프리셋 6종**: `medieval-village` 중세 마을 · `future-city` 미래 도시 · `zombie-survival-map` 좀비 생존게임 맵 · `space-station` 우주정거장 · `forest-river` 숲과 강 자연환경 · `apartment-interior` 실사형 아파트 내부 (+ 자유 키워드 조합 `freeform`)
- **수정자**: 밤/노을/낮, 비/눈/안개, 크게/작게, 조밀/여유, 사막/설원, "나무 4그루" 같은 개수 지정
- **동작**: `api/v1/assets.json` 검색·선정(중복 없음) → 실측 치수 AABB 충돌 회피 배치(바닥 `y=0`, 3/4지수 회전) → 절차적 지형·도로·광장·담벽·울타리·강·물·징검다리·플랫폼·방 벽/창/문/마루 생성 → 에셋 GLB를 병합한 실제 GLB + 배치 매니페스트 JSON
- **엔진**: [`scene_generator/scene_generator.py`](scene_generator/scene_generator.py)(Python 표준 라이브러리) · [`scene_generator/scene_generator.mjs`](scene_generator/scene_generator.mjs)(JS 트윈, Node 패리티 테스트 통과) · 브라우저 페이지 <https://hanpan-rest-arcade.blogspot.com/p/ai-scene-generator.html> (Three.js 미리보기 + `GLTFExporter` 원클릭 GLB)
- **씬 LOD 팩**: `scene_generator/pack/` 112종 (브라우저 raw GitHub CORS 로딩용 파생 LOD ≤ 약 4.8k tris·≤384px 텍스처, 원본 풀퀄은 카탈로그/Release 그대로)

### 7.8 Open 3D Command Engine — `execute_3d_commands`

외부 AI 에이전트가 3DFreeland의 실제 3D 엔진을 **JSON 명령 8종**으로 직접 조작하는 공개 명령 계층입니다. Python(`command_engine/command_engine.py`)과 JS(`command_engine/command_engine.mjs`: Node·브라우저·Cloudflare Worker) 트윈 엔진이 같은 명령을 같은 의미로 실행합니다.

| op | 하는 일 | 주요 파라미터 |
| --- | --- | --- |
| `search` | 카탈로그 404종 검색 | `query`, `limit`, `category`, `license`, `format`, `usecase`, `max_triangles`, `sort` |
| `create` | 기본 도형(`box`·`sphere`·`cylinder`·`cone`·`torus`·`plane`·`capsule`) 또는 카탈로그 에셋 생성 | `shape`, `size`, `radius`, `height`, `color`, `material`, `position`, `rotation_y`, `scale`, `name` / `asset_id`·`query` |
| `place` | 카탈로그 에셋 배치(위치 생략 시 충돌 회피 자동 배치) · 기존 엔티티 이동 | `query`·`asset_id`, `position`, `rotation_y`, `scale`, `on_ground`, `target` |
| `modify` | 위치·회전·스케일·재질/색상·표시 변경 | `target`(id/이름/`last`/`all`), `position`, `rotation`·`rotation_y`, `scale`, `material`{color, metalness, roughness, opacity, emissive}, `visible`, `relative` |
| `optimize` | 장면 전체 기준 삼각형 최적화(버텍스 클러스터링) | `target`, `preset`(mobile-game·web·vr-ar·pc-game·archviz·render·3d-printing), `ratio`, `target_triangles`, `keep_textures` |
| `build_scene` | 자연어 → 카탈로그 에셋 + 절차적 환경 엔티티 | `prompt`, `preset`, `seed`, `max_assets`, `only_pack`, `clear` |
| `save` | `.freeland` 프로젝트 JSON + Git 커밋 페이로드 (+ 동의 시에만 커뮤니티 제출 JSON) | `name`, `git`{path, message, branch, repo}, `consent`{agreed:true, statement, confirmed_by}, `title`, `description` |
| `export` | 장면 GLB(텍스처 포함)·OBJ(+MTL)·STL 생성 | `format`(glb·obj·stl), `filename`, `path` |

```bash
# MCP 도구 (Python / Node / Worker 공통) — JSON 명령 시퀀스
execute_3d_commands({
  "commands": [
    {"op": "build_scene", "prompt": "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루", "seed": 42, "max_assets": 8},
    {"op": "place", "query": "모닥불", "position": [5, 0, 5], "name": "campfire_east"},
    {"op": "modify", "target": "campfire_east", "material": {"emissive": "#ff7a1a"}},
    {"op": "optimize", "target": "all", "preset": "mobile-game"},
    {"op": "export", "format": "glb"},
    {"op": "save", "name": "medieval-well-plaza"}
  ],
  "output_dir": "./out"
})

# 자연어 한 줄 — build_scene → optimize → export → save 자동 변환
execute_3d_commands({"instruction": "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, 최적화해서 GLB로 내보내고 저장해"})

# REST (로컬 HTTP 서버)
curl -X POST http://127.0.0.1:8787/api/v1/commands -H 'Content-Type: application/json' \
  -d '{"instruction":"해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, GLB로 내보내기","output_dir":"./out"}'
```

- **브라우저 실행기**: <https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html> — JSON 명령 편집기 + Three.js 미리보기 + GLB/OBJ/STL/.freeland 다운로드 + URL 파라미터(`?project=`·`?cmd=`·`?instruction=`) + `postMessage` API(`df:command-engine:run` / `result`) + `window.DFCommandEngine`
- **엔진**: [`command_engine/command_engine.py`](command_engine/command_engine.py) · [`command_engine/command_engine.mjs`](command_engine/command_engine.mjs) (기존 `sdk/js/geometry.mjs`·`scene_generator/scene_generator.mjs` 재사용) · 문서 [`command_engine/README.md`](command_engine/README.md)
- **실행 가능한 예제·결과물**: [`examples/command_engine/`](examples/command_engine) — 완성 프로젝트 JSON 2종, Python/Node/MCP 클라이언트 예제, 실행 결과 GLB·OBJ·STL·`.freeland`
- **동의 기반 공개 순환**: AI가 만든 장면은 3D 미리보기를 본 사용자가 **체크박스 + 확인 버튼**으로 명시 동의했을 때만 제출 JSON(`3dfreeland.submission/1.0`, CC BY 4.0 출처 포함)과 GLB가 준비되어 커뮤니티 업로드(운영자 검토)로 이어지고, 공개된 작품은 `api/v1/assets.json`·MCP 검색(`cm-*`)으로 다시 노출됩니다. postMessage·URL 경로로는 공개 등록이 차단됩니다.

## 8. AI Agent Asset Network API (`api/v1` · `llms.txt`)

[`api/v1/assets.json`](api/v1/assets.json) 은 에셋 404종 통합 데이터(id, 한/영 제목·설명, 카테고리, 실제 치수 X/Y/Z(m), 삼각형·정점·메시 수, 품질 점수, 포맷, 라이선스, 용도 태그, 비로그인 직링크)입니다. 정적 JSON은 CORS `*`로 브라우저에서 바로 fetch할 수 있습니다.

- MCP 매니페스트: [`api/v1/mcp-manifest.json`](api/v1/mcp-manifest.json) (v2.2.0 · 도구 10종 · 전송·설치·엔드포인트)
- Open 3D Command Engine(브라우저 JSON 명령 실행기): <https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html>
- AI 장면 생성기(브라우저 3D 미리보기 + 원클릭 GLB): <https://hanpan-rest-arcade.blogspot.com/p/ai-scene-generator.html>
- 서버 단일 파일: [`api/v1/3dfreeland_mcp_server.py`](api/v1/3dfreeland_mcp_server.py) (= `mcp/python/3dfreeland_mcp_server.py`)
- 사람이 쓰는 페이지: <https://hanpan-rest-arcade.blogspot.com/p/ai-agent-asset-network.html>
- 데이터 출처: `catalog/assets.json`(GitHub Releases 원본 패키지) + 라이브 3DFreeland 사이트 `/api/assets` 메타데이터, 치수는 실제 GLB POSITION bounds 실측

---

## 9. 자동화 툴킷 & Blender · Godot · Unity · Unreal · SketchUp · VS Code 애드온

반복 업무 자동화 CLI와 Blender N-패널 애드온, Godot 4.x 에디터 플러그인, Unity 에디터 플러그인, Unreal Engine 5.x 에디터 플러그인, SketchUp 확장 프로그램, VS Code 확장 프로그램을 함께 배포합니다. 코드 라이선스는 MIT([`LICENSE-CODE`](LICENSE-CODE)), 3D 에셋은 CC BY 4.0입니다.

| 경로 | 설명 |
| --- | --- |
| [`tools/automation/`](tools/automation/) | 단일 CLI 파이프라인 `python3 -m tools.automation` — 표준 에셋 스키마·검증, 한/영 SEO·JSON-LD(`3DModel`+`ItemList`+`FAQPage`), `sitemap.xml`, Blogger HTML 패키지, Pinterest/X 배치 결과물(JSON·CSV·이미지), API 동기화, 미디어 헬퍼(tex2k·webp·webglb·p3lib) |
| [`blender-addon/`](blender-addon/) | Blender 4.x / 5.0 애드온 — 3DFreeland N-패널에서 키워드·카테고리 검색(실시간 API + 오프라인 캐시), 썸네일·메타·삼각형·규격·CC BY 4.0 표시, 원클릭 GLB 임포트(씬 원점 또는 3D 커서, 바닥 Z=0 정렬) |
| [`godot-addon/`](godot-addon/) | Godot 4.x 에디터 플러그인(`addons/3dfreeland/`) — 독에서 키워드(한/영)·카테고리·정렬 검색(실시간 API + `user://3dfreeland_cache/` 오프라인 캐시), 썸네일·삼각형·크기(m)·CC BY 4.0 표시, **원클릭 GLB 임포트**(크기/SHA-256 검증 → `res://assets/3dfreeland/<id>.glb` → 현재 3D 씬에 `Node3D` 홀더 배치, 바닥 y=0) |
| [`unity-package/`](unity-package/) | Unity 2021.3+ 에디터 플러그인(UPM `com.dfreeland.assets` · `.unitypackage`) — **Window > 3DFreeland > Asset Browser**에서 키워드(한/영)·카테고리·정렬 검색(실시간 API + `Library/3DFreelandCache/` 오프라인 캐시), 썸네일(`catalog/thumbs-jpg/`)·삼각형·크기(m)·CC BY 4.0 표시, **원클릭 임포트**(크기/SHA-256 검증 → `Assets/3DFreeland/<id>.glb` → glTFast 임포트, 미설치 시 **OBJ + MTL + 2K 텍스처 폴백** → 현재 씬에 `3DFreeland_<id>` 홀더 배치, 바닥 y=0, `DFreelandMetadata` 기록) |
| [`unreal-plugin/`](unreal-plugin/) | Unreal Engine 5.1~5.5 에디터 플러그인(`DFreelandAssets/`, Python 전용 · C++ 컴파일 없음) — **Tools > 3DFreeland Asset Browser**에서 키워드(한/영)·카테고리·정렬 검색(실시간 API + `Saved/3DFreelandCache/` 오프라인 캐시), 썸네일·삼각형·크기(m)·CC BY 4.0 표시(Qt 창 → Tkinter → 로컬 Web UI 자동 선택), **원클릭 임포트**(GLB 크기/SHA-256 검증 → `AssetImportTask`/Interchange로 `/Game/3DFreeland/<id>/` 임포트, 실패 시 **FBX + 2K 텍스처 → OBJ + MTL 폴백** → 현재 레벨에 `3DFreeland_<id>` 액터 배치, 바닥 z=0, 액터 태그·에셋 메타데이터·JSON 사이드카에 `df_asset_id`·`df_license`·`df_attribution` 기록) |
| [`sketchup-extension/`](sketchup-extension/) | SketchUp 2017+ 확장 프로그램(`.rbz`) — **Extensions > 3DFreeland: 무료 3D 에셋 브라우저** `UI::HtmlDialog`에서 키워드(한/영)·카테고리·정렬 검색(실시간 API + `~/3DFreeland/cache/` 오프라인 캐시), JPEG 썸네일·삼각형·크기(m)·CC BY 4.0 출처 표시, **원클릭 임포트**(OBJ + MTL + `TEXTURE_2K` 압축 해제 → STL → GLB(SketchUp 2024+) → 통합 ZIP 자동 폴백, 크기/SHA-256 검증 → `model.import` → 바닥 z=0·XY 원점 그룹 배치, `AttributeDictionary("3DFreeland")`에 `df_asset_id`·`df_license`·`df_attribution` 기록) |
| [`vscode-extension/`](vscode-extension/) | VS Code 1.85+ 확장 프로그램(`.vsix`, 의존성 0) — **명령 팔레트 `3DFreeland: Open Asset Browser`** / Activity Bar **3DFreeland → 3D Assets** / `3DFreeland: Search Assets...`(Quick Pick). 한/영 검색·카테고리·정렬(실시간 API + 확장 저장소 오프라인 캐시), 썸네일·메타·CC BY 4.0 표시, **three.js(r160 벤더 포함) 3D 미리보기**, **원클릭 워크스페이스 다운로드**(GLB · OBJ+MTL+2K 텍스처 · STL · glTF/BLEND/FBX/TEXTURE_2K/통합 ZIP, 크기/SHA-256 검증, `ATTRIBUTION.txt`·`dfreeland.json`) 및 **코드 스니펫 삽입**(Three.js · React Three Fiber · Babylon.js · A-Frame · HTML `<model-viewer>` + CC BY 4.0 출처 주석) |

### Blender 애드온 설치

1. Releases에서 `3dfreeland_blender_addon.zip` (또는 `3dfreeland_blender_addon.py`) 내려받기 → <https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/tools-v1.0.0>
2. Blender **Edit > Preferences > Add-ons > Install from Disk...**에서 선택 후 **3DFreeland Free 3D Assets** 활성화
3. 3D 뷰포트 **N** 키 → **3DFreeland** 탭 → **카탈로그 새로고침** → 검색 → **원클릭 임포트 (GLB)**

### Godot 애드온 설치

1. Releases에서 `3dfreeland_godot_addon.zip` 내려받기 → <https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/godot-addon-v1.0.0>
2. Godot 프로젝트 폴더에 zip을 풀면 `res://addons/3dfreeland/` 설치 → **프로젝트 > 프로젝트 설정 > 플러그인**에서 **3DFreeland Free 3D Assets** 활성화
3. 에디터 오른쪽 **3DFreeland** 독 → 검색 → 에셋 선택 → **원클릭 임포트 (GLB → 씬 배치)** (3D 씬을 연 상태)

검증: Godot 4.8-stable · 4.3-stable에서 기능 테스트 53/53 + 에디터 통합 테스트 9/9 통과(스크립트 오류 0). 자세한 내용은 [`godot-addon/addons/3dfreeland/README.md`](godot-addon/addons/3dfreeland/README.md).

### Unity 에디터 플러그인 설치

1. **UPM git URL**: Package Manager > **+** > **Add package from git URL...** → `https://github.com/rjswnto789-sketch/3dfreeland-assets.git?path=/unity-package/com.dfreeland.assets#main`
   (또는 [Releases `unity-addon-v1.0.0`](https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/unity-addon-v1.0.0)의 `com.dfreeland.assets-1.0.0.tgz`를 **Add package from tarball...**, `3dfreeland_unity_package.zip`을 풀어 `<Project>/Packages/com.dfreeland.assets/`, `3DFreelandAssetsUnity-1.0.0.unitypackage`를 **Assets > Import Package > Custom Package...**)
2. 메뉴 **Window > 3DFreeland > Asset Browser** → 검색 → 에셋 선택 → **원클릭 임포트 (GLB/OBJ → 씬 배치)**
3. GLB 임포트에는 glTFast(`com.unity.cloud.gltfast`)가 필요하며 창에서 감지·원클릭 설치를 안내합니다. 미설치 시 OBJ + MTL + 2K 텍스처 폴백으로 임포트합니다.

검증: Roslyn C# 9 컴파일(Unity API 스텁, 경고 0) · tree-sitter 구문 오류 0 · 로직 테스트 59/59(실카탈로그 274종 검색·정렬·요약, SHA-256 검증/불일치 거부, web GLB 해시 기록, TEXTURE_2K ZIP 추출 50장, 썸네일 274장) · zip/tgz/.unitypackage 패키징 일치 검증. 자세한 내용은 [`unity-package/com.dfreeland.assets/README.md`](unity-package/com.dfreeland.assets/README.md).

### Unreal Engine 에디터 플러그인 설치

1. [Releases `unreal-addon-v1.0.0`](https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/unreal-addon-v1.0.0)에서 `3dfreeland_unreal_plugin.zip`을 내려받아 `<프로젝트>/Plugins/`에 풉니다 → `<프로젝트>/Plugins/DFreelandAssets/DFreelandAssets.uplugin`
2. Unreal Editor 5.1 ~ 5.5에서 프로젝트를 열면 자동 활성화됩니다(`EnabledByDefault`, 내장 `Python Editor Script Plugin` · `Editor Scripting Utilities` 자동 활성화). 필요하면 **편집 > 플러그인 > 편집기 > 3DFreeland Free 3D Assets**에서 확인합니다.
3. 메뉴 **Tools > 3DFreeland Asset Browser** → 검색 → 에셋 선택 → **원클릭 임포트 (GLB → 레벨 배치)**. UI는 편집기 환경에 따라 Qt(PySide6/PySide2/QtPy/PyQt) 창 → Tkinter 창 → 로컬 Web UI(`http://127.0.0.1:8765/<token>/`, 표준 라이브러리 서버) 순으로 자동 선택됩니다. C++ 컴파일이 필요 없습니다.

검증: 112개 정적 검사(레이아웃·uplugin JSON·AST 구문·구조·비밀정보 스캔·zip 일치) + 단위 테스트 90/90(가짜 `unreal` 모듈 + 로컬 HTTP 서버: 실카탈로그 검색·정렬·요약, Releases 원본 GLB·web GLB·커뮤니티 FBX 후보, SHA-256 불일치 거부, GLB→FBX→OBJ 폴백, 바닥 z=0 정렬, 메타데이터, Qt/Web UI 경로, 메뉴 등록) · `3dfreeland_unreal_plugin.zip` 결정적 패키징·SHA-256 검증. 자세한 내용은 [`unreal-plugin/DFreelandAssets/README.md`](unreal-plugin/DFreelandAssets/README.md).

### SketchUp 확장 프로그램 설치

1. [Releases `sketchup-addon-v1.0.0`](https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/sketchup-addon-v1.0.0)에서 `3dfreeland_sketchup_extension.rbz`를 내려받아 SketchUp **창(Extensions) > 확장 프로그램 관리(Extension Manager) > 설치(Install Extension)** 에서 선택합니다.
2. 메뉴 **Extensions > 3DFreeland: 무료 3D 에셋 브라우저** (또는 툴바 **3D** 아이콘) → 검색 → 에셋 선택 → **⬇ 원클릭 임포트** (OBJ + MTL + 2K 텍스처 → STL → GLB → 통합 ZIP 자동 폴백, 크기/SHA-256 검증 후 `model.import`, 바닥 z=0·XY 원점 정렬).
3. GLB 직접 임포트는 SketchUp 2024.0 이상 Pro/Studio에서 동작하며, Releases 원본이 있는 130종은 모든 데스크톱 SketchUp에서 OBJ + MTL + 2K 텍스처로 임포트됩니다.

검증: Ruby 단위 테스트 39/39(293 assertions, 실카탈로그 404종 + 로컬 HTTP 서버 + 가짜 SketchUp 모델) · 브라우저 UI 테스트 11/11(Node) · 정적 검사 82/82(`ruby -c`, `node --check`, JS↔Ruby 콜백·브리지 일치, 비밀정보 스캔, `.rbz` 결정적 빌드·바이트 일치·SHA-256). 자세한 내용은 [`sketchup-extension/dfreeland_assets/README.md`](sketchup-extension/dfreeland_assets/README.md).

### VS Code 확장 프로그램 설치

1. [Releases `vscode-addon-v1.0.0`](https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/vscode-addon-v1.0.0)에서 `3dfreeland_vscode_extension-1.0.0.vsix`를 내려받아 VS Code **Extensions > … > Install from VSIX...** 로 설치합니다(`code --install-extension 3dfreeland_vscode_extension-1.0.0.vsix`).
2. **명령 팔레트 `3DFreeland: Open Asset Browser`** 또는 Activity Bar **3DFreeland → 3D Assets** → 검색 → 에셋 선택 → **🧊 3D 미리보기**(three.js) · **⬇ 워크스페이스에 다운로드** · **⌨ 코드 스니펫 삽입**(Three.js / React Three Fiber / Babylon.js / A-Frame / HTML `<model-viewer>`, CC BY 4.0 출처 주석 자동 포함).
3. 명령 팔레트 **`3DFreeland: Search Assets...`** 로 키워드 → Quick Pick 검색, **`3DFreeland: Refresh Catalog`** 로 카탈로그 갱신.

검증: Node 단위 테스트 27/27(실카탈로그 404종 검색·정렬·요약, 로컬 HTTP 서버 다운로드 200·302·404, 크기/SHA-256 불일치 거부, OBJ+MTL+2K 텍스처 해제, 웹 GLB 해시 기록·변경 감지, 미리보기 캐시, ZIP 경로 이탈 차단, 스니펫 5개 프레임워크 × GLB/OBJ/STL, 가짜 `vscode` 모듈로 웹뷰 HTML/CSP·카탈로그 캐시 폴백·다운로드·상대 경로 스니펫 삽입·Quick Pick·명령 등록) · 정적 검사 + VSIX 검증 144/144(vsce 패키징, 매니페스트, 소스 바이트 일치, SHA-256). 자세한 내용은 [`vscode-extension/README.md`](vscode-extension/README.md).

### 자동화 툴킷 빠른 실행

```bash
# 최신 배치 10종 드라이런 (외부 게시 없음) → pipeline_report.json + 모든 산출물
python3 -m tools.automation pipeline --latest 10 --out dist/automation --dry-run

# 테스트 (11개)
python3 -m unittest tools.automation.tests.test_dryrun -v
```

자세한 사용법은 [`tools/automation/README.md`](tools/automation/README.md), [`blender-addon/README.md`](blender-addon/README.md), [`godot-addon/addons/3dfreeland/README.md`](godot-addon/addons/3dfreeland/README.md), [`unity-package/com.dfreeland.assets/README.md`](unity-package/com.dfreeland.assets/README.md), [`unreal-plugin/DFreelandAssets/README.md`](unreal-plugin/DFreelandAssets/README.md), [`sketchup-extension/dfreeland_assets/README.md`](sketchup-extension/dfreeland_assets/README.md), [`vscode-extension/README.md`](vscode-extension/README.md)를 보세요.
