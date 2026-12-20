# 3DFreeland Free 3D Assets — SketchUp 확장 프로그램 v1.0.0

SketchUp 안에서 3DFreeland의 무료 3D 에셋 **284종**(CC BY 4.0)을 검색하고 **원클릭으로 현재 모델에 임포트**하는 무료 확장 프로그램입니다.
코드 라이선스는 MIT, 임포트하는 3D 에셋은 CC BY 4.0(출처: 3DFreeland · 최건주)입니다.

- 저장소: <https://github.com/rjswnto789-sketch/3dfreeland-assets>
- Release: <https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/sketchup-addon-v1.0.0>
- 카탈로그 API: <https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json>

## 설치

| 방법 | 내용 |
| --- | --- |
| **RBZ (권장)** | [Releases `sketchup-addon-v1.0.0`](https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/sketchup-addon-v1.0.0)의 `3dfreeland_sketchup_extension.rbz`를 내려받아 SketchUp **창 > 확장 프로그램 관리(Extension Manager) > 설치(Install Extension)** 에서 선택 |
| **저장소에서 직접** | `sketchup-extension/dfreeland_assets.rb`와 `sketchup-extension/dfreeland_assets/` 폴더를 SketchUp **Plugins** 폴더에 복사 |

- 설치 후 `3DFreeland Free 3D Assets`가 자동 활성화됩니다. (Extensions > Extension Manager에서 확인)
- SHA-256은 Release의 `SHA256SUMS_sketchup.txt`에 있습니다.
- 지원: SketchUp 2017 이상 데스크톱(Windows / macOS). `UI::HtmlDialog`, `Sketchup::Http::Request` 사용.

## 사용법

1. 메뉴 **Extensions > 3DFreeland: 무료 3D 에셋 브라우저** 또는 툴바의 **3D** 아이콘을 누릅니다.
2. 검색창에 한글/영어 키워드(예: `소파`, `sofa`, `CNC 밀링`, `wine cellar`)를 입력하고 카테고리·정렬을 고릅니다.
3. 에셋을 클릭해 썸네일·삼각형·크기(m)·텍스처·포맷·**CC BY 4.0 출처**를 확인한 뒤 **⬇ 원클릭 임포트**를 누릅니다.
4. 다운로드(크기 + SHA-256 검증) → (필요 시 압축 해제) → `model.import` → 그룹 생성 → **바닥 z=0 · XY 중심 원점 정렬** → `3DFreeland` 속성 사전 기록까지 자동으로 끝납니다.

### UI 기능

- **실시간 + 오프라인**: `api/v1/assets.json`을 `Sketchup::Http::Request`로 받아 `~/3DFreeland/cache/catalog/`에 캐시합니다. 네트워크가 없거나 실패하면 캐시로 자동 전환하고, 캐시가 24시간보다 오래되면 자동 새로고침합니다.
- **검색**: 한/영 키워드(공백으로 여러 단어 AND), 카테고리 8종, 정렬 6종(관련도 · 품질 점수 · 삼각형 많은/적은 순 · 이름 · 최신).
- **에셋 정보**: JPEG 썸네일(`catalog/thumbs-jpg/<id>.jpg`), 한/영 제목, 삼각형·메시·재질 수, 크기(가로×깊이×높이 m), 텍스처 해상도·세트, 포맷, 품질 점수, 갱신일.
- **라이선스 표시**: CC BY 4.0(상업 이용·개작·재배포 가능, 출처 표시 필수) · 제작 최건주 (3DFreeland) · 출처 문구 복사 · 에셋 페이지 열기.
- **진행률**: 다운로드 → 검증(SHA-256) → 압축 해제 → SketchUp 임포트 단계와 실패 시 다음 방법으로의 자동 전환을 표시합니다. **취소** 가능.
- **캐시 폴더 열기**: 다운로드한 모델이 저장된 폴더를 엽니다.

## 원클릭 임포트 순서

에셋마다 아래 방법을 순서대로 시도하고, 실패하면 다음 방법으로 자동 전환합니다.

| 순위 | 방식 | 대상 | 비고 |
| --- | --- | --- | --- |
| 1 | **OBJ + MTL + 2K 텍스처 ZIP** | Releases 원본 7종 포맷이 있는 **130종** | OBJ·MTL·`TEXTURE_2K` zip을 내려받아 검증 후 같은 폴더에 압축 해제 → `model.import` (Meters, Y/Z 스왑, 텍스처 맵 포함). 모든 데스크톱 SketchUp 지원 |
| 2 | **STL** | 같은 130종 | 지오메트리만(재질 없음) |
| 3 | **GLB** | Releases GLB 130종 / 웹 배포 GLB **151종** | SketchUp **2024.0 이상** Pro/Studio의 네이티브 glTF 임포트. 이전 버전이면 실패 후 다음 후보로 넘어감 |
| 4 | **통합 ZIP** | Releases `COMPLETE` zip 130종 | 압축을 풀어 `.obj` → `.dae` → `.stl` → `.glb` 순으로 찾아 임포트 |

- 다운로드 파일은 카탈로그의 **바이트 크기 + SHA-256**으로 검증하며, 불일치하면 저장하지 않고 해당 방법을 실패 처리합니다.
- 웹 GLB(해시가 카탈로그에 없음)는 `specs.web_glb_bytes`로 크기를 확인하고 첫 다운로드의 SHA-256을 `cache/verify/<id>.json`에 기록해 이후 변조·내용 변경을 감지합니다.
- 이전 다운로드가 검증을 통과하면 캐시에서 바로 재사용합니다.
- 커뮤니티 에셋 3종은 카탈로그에 직접 다운로드 링크가 없어 **에셋 페이지 열기**로 안내합니다.

### 배치와 속성

- 임포트한 지오메트리는 `3DFreeland — <한글 제목>` 그룹으로 묶고, 합산 경계 상자의 **XY 중심을 원점(0,0,0)** 에, **최저점을 z=0** 에 맞춥니다(단위: m 기준 SketchUp 내부 인치로 변환).
- 그룹의 **`AttributeDictionary("3DFreeland")`** 에 기록되는 값:

| 키 | 내용 |
| --- | --- |
| `df_asset_id` | 에셋 ID (예: `wine-cellar-cabinet-oak`) |
| `df_license` | 라이선스 ID (예: `CC BY 4.0`) |
| `df_attribution` | CC BY 출처 문구(제목·제작자·라이선스 URL·에셋 페이지) |
| `df_license_url` | 라이선스 원문 URL |
| `df_source_url` | 에셋 페이지 URL |
| `df_title`, `df_author` | 한/영 제목, 제작자 |
| `df_format`, `df_file`, `df_import_sha256`, `df_import_url` | 임포트한 파일 형식·이름·SHA-256·출처 URL |
| `df_plugin_version`, `df_imported_at` | 확장 프로그램 버전, 임포트 시각(UTC) |

같은 값 중 `df_asset_id` · `df_license` · `df_attribution`은 그룹 정의(definition)에도 기록됩니다.

## 캐시 위치

```
~/3DFreeland/cache/
  catalog/assets.json, assets.meta.json   카탈로그 캐시 + 갱신 기록
  models/<asset-id>/<파일들>              검증된 OBJ·MTL·텍스처·STL·GLB·압축 해제 결과
  verify/<asset-id>.json                  웹 GLB SHA-256 기록
  tmp/                                    다운로드 임시 파일
```

Extensions > 3DFreeland Free 3D Assets > **캐시 폴더 열기 / 캐시 비우기**로 관리할 수 있습니다. (캐시 비우기는 카탈로그·검증 기록·임시 파일만 지우고 모델 파일은 유지합니다.)

## 문제 해결

- **GLB 임포트 실패**: SketchUp 2024.0 이상 Pro/Studio에서만 `.glb`를 직접 임포트합니다. 실패하면 메시지에 안내가 표시되고, Releases 원본이 있는 에셋은 앞순위 OBJ로 이미 처리됩니다. 웹 GLB 전용 151종은 SketchUp 2024 이상에서 사용하거나, 에셋 페이지에서 받아 Blender 등으로 OBJ/STL 변환 후 `File > Import` 하세요.
- **텍스처가 안 보임**: OBJ와 같은 폴더에 MTL·텍스처 JPG가 있는지 [캐시 폴더]에서 확인하세요. `TEXTURE_2K` 다운로드 실패는 임포트를 막지 않고 경고만 표시합니다.
- **큰 모델이 느림**: 10만~20만 삼각형 원본이 그대로 들어옵니다(다운로드 용량과 품질 보존 원칙). SketchUp에서 임포트 후 필요하면 그룹을 열어 축소하세요.
- **카탈로그를 못 불러옴**: [↻ 새로고침]을 누르거나 네트워크 연결을 확인하세요. 오프라인에서는 마지막 캐시를 사용합니다.
- **방화벽/프록시**: `raw.githubusercontent.com`, `github.com`, `hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site`의 HTTPS 접속이 필요합니다.

## 파일 구성

| 파일 | 내용 |
| --- | --- |
| `dfreeland_assets.rb` | 확장 로더 — `SketchupExtension` 등록 (`dfreeland_assets/main.rb` 연결) |
| `dfreeland_assets/main.rb` | 메뉴·툴바·`UI::HtmlDialog`, `SketchupTransport`(비동기 `Sketchup::Http::Request`), JS↔Ruby 콜백 |
| `dfreeland_assets/api_client.rb` | 카탈로그 파싱, 한/영 검색·정렬, 요약, 임포트 계획, 캐시, HTTP(Net::HTTP), 크기/SHA-256 검증 |
| `dfreeland_assets/importer.rb` | ZIP 해제(경로 이탈 차단), `AssetImporter` 파이프라인, `model.import` 옵션, 배치 변환, `AttributeDictionary("3DFreeland")` 기록 |
| `dfreeland_assets/html/browser.html` · `browser.js` · `browser.css` | HtmlDialog UI (외부 라이브러리·CDN 없음) |
| `dfreeland_assets/icons/` | 툴바 아이콘 (24×24, 48×48 PNG) |
| `../build_rbz.py` | 결정적 `.rbz` 패키징 + `SHA256SUMS_sketchup.txt` |
| `../tests/test_sketchup_extension.rb` | Ruby 단위 테스트 39개 (실카탈로그 284종 + 로컬 HTTP 서버 + 가짜 SketchUp 모델) |
| `../tests/test_browser_ui.mjs` | 브라우저 UI 로직(Node) 테스트 11개 |
| `../tests/validate_sketchup_extension.py` | 정적 검사 + `.rbz` 바이트 일치·체크섬·비밀정보 스캔 |

## 검증

- **Ruby 단위 테스트 39/39 통과** (293 assertions) — 실카탈로그 284종 검색·정렬·요약·임포트 계획, Releases OBJ+MTL+2K 텍스처 다운로드→검증→압축 해제→`model.import`→그룹 배치(z=0·원점)·속성 기록, SHA-256·크기 불일치 거부와 다음 방법 폴백(OBJ→STL→GLB→통합 ZIP), 웹 GLB 해시 기록·변경 감지, TEXTURE_2K 선택 실패 허용, 캐시 재사용(재다운로드 0회), Zip 경로 이탈 차단, 취소, 예외 시 abort.
- **브라우저 UI 테스트 11/11 통과** (Node) — JS 검색·카테고리·정렬·요약·임포트 계획이 Ruby와 동일한 결과.
- **정적 검사** — `ruby -c` 구문 검사, `node --check`, JS↔Ruby 콜백·브리지 이름 일치, HTML ID 참조, 비밀정보 스캔, `.rbz` 결정적 빌드·바이트 일치·SHA-256.
- SketchUp 실제 앱은 샌드박스에 없어 **에디터 실행 자체는 미검증**이며, SketchUp API 호출 경로는 가짜 `Geom`/모델로 검증했습니다.

## 라이선스

- 확장 프로그램 코드: MIT (`LICENSE-CODE`)
- 3D 에셋: CC BY 4.0 — 출처 표시(최건주 · 3DFreeland, <https://hanpan-rest-arcade.blogspot.com/>) 시 상업 이용·개작·재배포 가능. 일부 참고 이미지 기반 에셋은 라이선스가 다르므로 UI에 표시되는 라이선스와 `df_license` 값을 확인하세요.
