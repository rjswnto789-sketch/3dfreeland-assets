# 3DFreeland Assets — 무료 3D 에셋 원본 배포소

[3DFreeland](https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site)에서 공개하는 **무료 3D 에셋의 원본 고밀도 패키지**를 GitHub Releases로 배포하고, 메타데이터·SHA-256·다운로드 직링크를 한 곳에 정리한 카탈로그 저장소입니다.

- **라이선스**: 모든 에셋 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (출처 표시 시 상업 이용·재배포·개작 가능)
- **제작·저작자**: 최건주 (3DFreeland)
- **원본 품질**: 웹 미리보기용으로 폴리곤이나 텍스처를 낮추지 않습니다. Release에는 원본 고밀도 지오메트리와 2K PBR 텍스처를 그대로 담습니다.

---

## 1. 에셋 카탈로그 구조

```
catalog/
  assets.json          # 에셋 메타데이터 · SHA-256 · Release 직링크 인덱스
  previews/            # 에셋 대표 미리보기 (WebP)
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

## 3. AI Agent Asset Network API (`api/v1` · `llms.txt`)

AI 에이전트가 3DFreeland의 무료 3D 에셋을 자연어로 검색·조회·추천받아 로그인 없이 다운로드할 수 있도록 정리한 공개 정적 JSON API입니다. GitHub raw가 `access-control-allow-origin: *`를 반환해 브라우저에서 바로 fetch할 수 있습니다.

| 파일 | 설명 |
| --- | --- |
| [`api/v1/assets.json`](api/v1/assets.json) | 에셋 194종 통합 데이터 — id, 한/영 제목·설명, 카테고리, 실제 치수 X/Y/Z(m), 삼각형·정점·메시 수, 품질 점수(0~100)와 세부 산정, 지원 포맷, 라이선스, 용도별 추천 태그(mobile-game·pc-game·web·vr-ar·archviz·render·3d-printing), 비로그인 직링크 다운로드 URL(GitHub Releases + `/model/{id}`) |
| [`api/v1/mcp-manifest.json`](api/v1/mcp-manifest.json) | MCP(Model Context Protocol) 도구 정의 — `search_3d_assets`, `get_asset_spec`, `recommend_by_usecase`, `get_download_links` + 서버 설정 안내 |
| [`api/v1/3dfreeland_mcp_server.py`](api/v1/3dfreeland_mcp_server.py) | 위 도구 4종을 구현한 stdio MCP 서버 (Python 3.8+ 표준 라이브러리만) |
| [`llms.txt`](llms.txt) | AI 에이전트·크롤러용 안내 문서 |

```bash
# 전체 요약
curl -fsSL https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['counts']); [print(a['id'], a['specs']['dimensions_m'], a['quality']['score'], a['download']['web_glb_url'] or a['download']['page_url']) for a in d['assets'][:5]]"
```

- 사람이 쓰는 페이지: <https://hanpan-rest-arcade.blogspot.com/p/ai-agent-asset-network.html>
- 데이터 출처: `catalog/assets.json`(GitHub Releases 원본 패키지) + 라이브 3DFreeland 사이트 `/api/assets` 메타데이터, 치수는 실제 GLB POSITION bounds 실측
