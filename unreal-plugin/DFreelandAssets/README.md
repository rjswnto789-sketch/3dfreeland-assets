# 3DFreeland Free 3D Assets — Unreal Engine 5.x 에디터 플러그인

Unreal Editor 메뉴 **Tools > 3DFreeland Asset Browser**에서 3DFreeland의 무료 CC BY 4.0 3D 에셋을
검색하고 **원클릭으로 GLB/FBX를 `/Game/3DFreeland/<id>/`에 임포트해 현재 레벨에 바닥 z=0으로
배치**하는 무료 에디터 플러그인입니다. C++ 모듈이 없는 **Python 전용 플러그인**이라 컴파일 없이
**UE 5.1 ~ 5.5**에서 동작합니다 (내장 `Python Editor Script Plugin` · `Editor Scripting Utilities` 사용).

- 카탈로그: [`api/v1/assets.json`](https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json) (실시간 조회)
- 오프라인 캐시: `<Project>/Saved/3DFreelandCache/` (`assets.json`, `thumbs/`, `models/`, `verify/`)
- 임포트 위치: `/Game/3DFreeland/<id>/` → 배치 액터 `3DFreeland_<id>` (폴더 `3DFreeland/<id>`)

## 설치

1. [Releases `unreal-addon-v1.0.0`](https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/unreal-addon-v1.0.0)에서
   `3dfreeland_unreal_plugin.zip`을 내려받습니다.
2. zip을 `<프로젝트>/Plugins/`에 풉니다 →
   `<프로젝트>/Plugins/DFreelandAssets/DFreelandAssets.uplugin`
   (zip 안에 `DFreelandAssets/` 폴더가 들어 있으므로 `Plugins/`에서 바로 풀면 됩니다.)
3. Unreal Editor 5.1 ~ 5.5에서 프로젝트를 엽니다. `EnabledByDefault: true`라 자동으로 켜지고
   `PythonScriptPlugin` · `EditorScriptingUtilities`도 함께 활성화됩니다.
   필요하면 **편집 > 플러그인 > 편집기 > 3DFreeland Free 3D Assets**에서 확인하고 재시작합니다.
4. 메뉴 **Tools > 3DFreeland Asset Browser**를 클릭합니다.

> `DFreelandAssets` 폴더를 프로젝트의 `Plugins/`에 직접 복사하거나, 엔진 플러그인 폴더에 넣어
> 모든 프로젝트에서 쓸 수도 있습니다. `.uplugin`은 순수 JSON/텍스트 파일이라 수정·검토가 쉽습니다.

### UI 백엔드 (자동 선택)

`Tools > 3DFreeland Asset Browser`는 편집기 환경에 따라 세 가지 UI 중 가능한 것을 자동으로 엽니다.

| 순위 | 백엔드 | 조건 | 특징 |
| --- | --- | --- | --- |
| 1 | **Qt 창** | `PySide6` · `PySide2` · `QtPy` · `PyQt6/5` 중 하나가 편집기 Python에 있을 때 | 네이티브 검색창·썸네일 그리드·상세 패널·진행률 표시 |
| 2 | **Tkinter 창** | `tkinter` 사용 가능할 때 | 목록·상세·원클릭 임포트 (이미지 없음) |
| 3 | **로컬 Web UI** | 항상 사용 가능 (표준 라이브러리 `http.server`) | 기본 브라우저에 `http://127.0.0.1:8765/<token>/` 열림 — 썸네일·검색·원클릭 임포트 |

- Web UI 서버는 **127.0.0.1에만 바인딩**되고 세션마다 무작위 토큰 경로(`/<token>/`)를 쓰며,
  임포트 POST는 `X-DFreeland-Token` 헤더가 있어야 받습니다. 외부 네트워크에 열리지 않습니다.
- 임포트 요청은 `Editor > 타임라인`의 Slate post-tick 콜백이 게임 스레드에서 꺼내 실행합니다
  (`unreal.register_slate_post_tick_callback`).
- 특정 백엔드를 강제하려면 Python 콘솔에서
  `import dfreeland_browser; dfreeland_browser.open_browser(prefer="web")` (`"qt"`, `"tk"`, `"web"`).

## 기능

| 기능 | 내용 |
| --- | --- |
| **검색** | 키워드 한/영(예: `소파`, `sofa`, `CNC 밀링`, 다중 단어 AND), 카테고리 필터, 정렬(관련도 · 삼각형 적은/많은 순 · 이름 · 품질 점수 · 최신) |
| **실시간 + 오프라인 캐시** | 열 때마다 `api/v1/assets.json`을 실시간 조회해 `Saved/3DFreelandCache/assets.json`에 저장. 네트워크 실패·오프라인 모드면 캐시로 폴백 |
| **에셋 정보** | 썸네일(`catalog/thumbs-jpg/<id>.jpg`, 캐시됨), 한/영 제목, 분류, **삼각형**·메시·재질 수, **크기(m, 가로×깊이×높이)**, 텍스처 해상도·세트 수, 포맷, 품질 점수, 갱신일 |
| **라이선스·출처** | `CC BY 4.0 — 상업 이용·개작·재배포 가능, 출처 표시 필요` · 제작 최건주 (3DFreeland) · 출처 3DFreeland · **출처 문구 복사** · 에셋 페이지 열기 |
| **원클릭 임포트** | GLB 다운로드(**바이트 크기 + SHA-256 검증**) → `AssetImportTask`(UE5 Interchange glTF)로 `/Game/3DFreeland/<id>/` 임포트 → 현재 레벨에 배치 (바닥 z=0, XY 중심 맞춤) |
| **폴백** | GLB 임포트가 StaticMesh를 만들지 못하면 **FBX**(+ `TEXTURE_2K` zip을 같은 폴더에 압축 해제) → **OBJ + MTL**(+텍스처) 순으로 자동 재시도 |
| **배치 규칙** | 대상 위치: 지정 좌표 → 선택된 액터 위치 → 뷰포트 카메라 XY를 바닥(z=0)에 투영 → 월드 원점. 합산 바운딩 박스의 최저점을 z=0, XY 중심을 대상 XY에 맞춤 (끌 수 있음) |
| **메타데이터** | 액터 태그·에셋 메타데이터 태그·JSON 사이드카에 `df_asset_id`, `df_license`, `df_attribution` 등 기록 (아래 표) |

### GLB 선택 규칙

1. **GitHub Releases 원본 GLB**가 있는 에셋은 원본 고밀도 GLB(2K PBR 내장)를 내려받아
   카탈로그의 `bytes`와 `sha256`으로 검증합니다.
2. Releases GLB가 없는 에셋은 사이트의 **web GLB**(`web_glb_url`)를 내려받아
   `specs.web_glb_bytes`와 크기를 대조하고, SHA-256을 계산해 `Saved/3DFreelandCache/verify/<id>.json`에
   기록합니다. 이후 재다운로드 때는 이 기록과 대조하며, 내용이 바뀌면 경고와 함께 해시를 갱신합니다.
3. GLB 경로가 없는 커뮤니티 에셋은 Releases의 FBX/OBJ로 임포트합니다.

이미 검증을 통과한 파일이 캐시에 있으면 다시 내려받지 않습니다.

### 임포트 후 기록되는 메타데이터

| 위치 | 키 |
| --- | --- |
| **액터 태그** (`Actor.Tags`) | `3DFreeland`, `df_asset_id=…`, `df_title=…`, `df_category=…`, `df_license=CC BY 4.0`, `df_license_url=…`, `df_author=…`, `df_attribution=…`, `df_source=…`, `df_source_url=…`, `df_import_format=…`, `df_file_sha256=…`, `df_imported_at=…`, `df_plugin_version=1.0.0` |
| **에셋 메타데이터 태그** (`EditorAssetLibrary.set_metadata_tag`) | `df_asset_id`, `df_title`, `df_title_en`, `df_category`, `df_triangles`, `df_dimensions_m`, `df_license`, `df_license_url`, `df_author`, `df_attribution`, `df_source`, `df_source_url`, `df_page_url`, `df_release_url`, `df_import_format`, `df_download_source`, `df_file_sha256`, `df_file_bytes`, `df_floor_aligned`, `df_imported_at`, `df_plugin_version`, `df_cache_file` |
| **사이드카 JSON** | `<Project>/Content/3DFreeland/<id>/dfreeland_metadata.json` — 위 값 + `df_mesh_assets` 목록 |

출처 문구 형식:
`"대형 원목 와인 셀러 & 진열장 (Large Oak Wine Cellar Cabinet & Glass-Door Wine Display)" by 최건주 (3DFreeland) — CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), source: 3DFreeland https://…/model/wine-cellar-cabinet-oak`

## 사용법

1. **Tools > 3DFreeland Asset Browser**를 엽니다 (처음 열 때 카탈로그를 내려받아 캐시).
2. 검색어를 입력하거나 분류·정렬을 고르고, 목록에서 에셋을 선택해 썸네일·규격·라이선스를 확인합니다.
3. 레벨을 연 상태에서 **원클릭 임포트**를 누릅니다. (형식: 자동/GLB/FBX/OBJ, 바닥 z=0 정렬, 레벨 배치 선택)
4. GLB 다운로드 → SHA-256 검증 → `/Game/3DFreeland/<id>/` 임포트 → 현재 레벨에 `3DFreeland_<id>` 액터 배치.
   다운로드·임포트 동안 편집기가 잠시 멈출 수 있으며, 완료되면 요약(형식·크기·SHA-256·이동량·라이선스)을 보여줍니다.

### CLI (에디터 없이도 검색 가능 · 임포트는 에디터 안에서)

```bash
# 검색 (오프라인 캐시 사용)
py <Project>/Plugins/DFreelandAssets/Content/Python/dfreeland_browser.py --search "소파" --limit 10
py <Project>/Plugins/DFreelandAssets/Content/Python/dfreeland_browser.py --search CNC --json
py <Project>/Plugins/DFreelandAssets/Content/Python/dfreeland_browser.py --categories

# 에디터의 Python 콘솔 / Tools > Execute Python Script 에서 임포트
py -c "import sys; sys.path.append(r'<Project>/Plugins/DFreelandAssets/Content/Python'); import dfreeland_browser; dfreeland_browser.main(['--import','wine-cellar-cabinet-oak','--format','auto','--location','300,0,0'])"

# 또는 콘솔에서 직접
import dfreeland_importer, dfreeland_api
catalog = dfreeland_api.fetch_catalog()["catalog"]
dfreeland_importer.import_asset_by_id("wine-cellar-cabinet-oak", catalog=catalog)
```

## 폴더 구조

```
DFreelandAssets/
  DFreelandAssets.uplugin        플러그인 정의 (Content-only, PythonScriptPlugin 자동 활성화)
  README.md                      이 문서
  Content/Python/
    init_unreal.py               에디터 시작 시 Tools > 3DFreeland Asset Browser 메뉴 등록
    dfreeland_api.py             카탈로그 조회·오프라인 캐시·한/영 검색·정렬·썸네일·다운로드·SHA-256 검증 (표준 라이브러리)
    dfreeland_importer.py        AssetImportTask/Interchange 임포트, FBX/OBJ 폴백, 바닥 z=0 배치, 메타데이터 기록
    dfreeland_browser.py         Qt/Tkinter/Web UI, ImportQueue, Slate tick 펌프, CLI (unreal 없이도 import 가능)
```

## 문제 해결

- **메뉴가 안 보임**: 플러그인이 켜져 있는지, `Python Editor Script Plugin`이 활성화돼 있는지 확인하세요.
  Python 콘솔에서 `import init_unreal` 대신 `import dfreeland_browser; dfreeland_browser.open_browser()`를 직접 실행해도 됩니다.
- **GLB 임포트가 StaticMesh를 만들지 않음**: UE 5.1 일부 환경에서는 Interchange glTF 임포터가 없을 수 있습니다.
  플러그인은 자동으로 Releases FBX(+2K 텍스처)로 폴백하므로 결과는 동일합니다. BVH/Nanite·라이트맵 UV는 FBX 옵션에서 끕니다.
- **TLS 인증서 오류**: 편집기 Python에 시스템 CA 번들이 없는 경우를 위해 `certifi` → 검증 생략 컨텍스트 순으로
  폴백합니다. Releases 파일은 내려받은 뒤 SHA-256으로 다시 검증합니다.
- **웹 UI가 안 열림**: 표시된 `http://127.0.0.1:<port>/<token>/` 주소를 브라우저에 직접 붙여넣으세요.
  포트가 사용 중이면 다음 포트(8766~8770) 또는 임의 포트로 자동 이동합니다.
- **임포트 위치 바꾸기**: 레벨에서 액터를 먼저 선택한 뒤 임포트하면 그 액터 위치에 배치됩니다.

## 검증

`unreal-plugin/tests/`의 하네스가 Unreal Editor 없이(가짜 `unreal` 모듈 + 로컬 127.0.0.1 HTTP 서버)
검색·캐시·다운로드·SHA-256 검증·임포트/폴백·배치 정렬·메타데이터·Web UI 서버·메뉴 등록을 검증합니다.

```bash
python3 unreal-plugin/build_zip.py
python3 unreal-plugin/tests/validate_unreal_plugin.py
```

## 라이선스

코드: MIT ([`LICENSE-CODE`](https://github.com/rjswnto789-sketch/3dfreeland-assets/blob/main/LICENSE-CODE)) ·
불러오는 3D 에셋: CC BY 4.0 (제작 최건주 / 3DFreeland, 출처 표시 필요).
