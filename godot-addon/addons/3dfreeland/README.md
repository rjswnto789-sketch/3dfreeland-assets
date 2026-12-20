# 3DFreeland Free 3D Assets — Godot 4.x 에디터 플러그인

Godot 4.x 에디터 오른쪽 독(**3DFreeland**)에서 3DFreeland의 무료 CC BY 4.0 3D 에셋을 검색하고
**원클릭으로 GLB를 현재 열린 3D 씬에 배치**하는 에디터 플러그인입니다.

- 카탈로그: [`api/v1/assets.json`](https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json) (실시간 조회)
- 오프라인 캐시: `user://3dfreeland_cache/` (카탈로그 · 썸네일 · 검증 기록)
- 저장 위치: `res://assets/3dfreeland/<id>.glb`

## 설치

1. [Releases](https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/godot-addon-v1.0.0)에서
   `3dfreeland_godot_addon.zip`을 내려받습니다.
2. Godot 프로젝트 폴더(`project.godot`가 있는 곳)에 zip을 풉니다 →
   `res://addons/3dfreeland/` (`plugin.cfg`, `plugin.gd`, `dock.tscn`, `dock.gd`, `api_client.gd`, `importer.gd`, `README.md`)
3. Godot 에디터에서 **프로젝트 > 프로젝트 설정 > 플러그인** → **3DFreeland Free 3D Assets** 활성화
4. 에디터 오른쪽 독의 **3DFreeland** 탭을 엽니다 (탭을 끌어 왼쪽·다른 위치로 옮길 수 있습니다).

> 에디터 상단 **AssetLib**에 zip을 끌어다 놓고 Install로 설치해도 같은 위치(`res://addons/3dfreeland/`)에 설치됩니다.
> Godot 4.2 ~ 4.8에서 동작하며, 4.0 ~ 4.8의 UndoRedo API 차이를 모두 처리합니다.

## 기능

| 기능 | 내용 |
| --- | --- |
| **검색** | 키워드 한/영(예: `소파`, `sofa`, `CNC 밀링`, 다중 단어 AND), 카테고리 필터, 정렬(관련도 · 삼각형 적은/많은 순 · 이름 · 품질 점수 · 최신) |
| **실시간 + 오프라인 캐시** | 첫 실행·**새로고침** 시 `api/v1/assets.json`을 내려받아 `user://3dfreeland_cache/assets.json`에 저장. 네트워크 실패 또는 **오프라인 캐시만** 체크 시 캐시로 동작 |
| **에셋 정보** | 썸네일(캐시됨), 한/영 제목, 분류, **삼각형**·메시·재질 수, **크기(m, 가로×깊이×높이)**, 텍스처 해상도·세트 수, 포맷, 품질 점수, 갱신일 |
| **라이선스·출처** | `CC BY 4.0 — 상업 이용·개작·재배포 가능, 출처 표시 필요` · 제작 최건주 (3DFreeland) · 출처 3DFreeland · **3DFreeland 에셋 페이지 열기** 링크 |
| **원클릭 임포트** | GLB 다운로드(**바이트 크기 + SHA-256 검증**) → `res://assets/3dfreeland/<id>.glb` 저장 → 에디터 임포트 → 현재 열린 3D 씬에 `Node3D` 홀더(`3DFreeland_<id>`)로 즉시 배치 |
| **바닥 y=0 정렬** | Godot(Y-up) 기준으로 에셋 바운딩 박스의 최저점을 **y=0**, 가로·세로 중심을 **x=0 / z=0**에 맞춤 (끄면 원본 원점 유지) |
| **배치 위치** | **씬 원점** 또는 **선택한 노드 위치** (씬 트리에서 Node3D 선택 후 임포트) |
| **메타데이터** | 홀더 노드 메타에 `df_asset_id`, `df_title`, `df_title_en`, `df_category`, `df_triangles`, `df_dimensions_m`, `df_license`, `df_license_url`, `df_author`, `df_attribution`, `df_source`, `df_source_url`, `df_glb_path`, `df_glb_sha256`, `df_glb_bytes`, `df_glb_source`, `df_imported_at`, `df_addon_version` 기록 |
| **Undo/Redo** | 임포트는 `Ctrl+Z`로 되돌릴 수 있음 (EditorUndoRedoManager / UndoRedo 자동 선택) |

### GLB 선택 규칙

1. **GitHub Releases 원본 GLB**가 있는 에셋(현재 120종)은 원본 고밀도 GLB(2K PBR 내장)를 내려받아
   카탈로그의 `bytes`와 `sha256`으로 검증합니다.
2. Releases가 없는 에셋(커뮤니티 등록분)은 사이트의 **web GLB**(`web_glb_url`)를 내려받아
   `specs.web_glb_bytes`와 크기를 대조하고, SHA-256을 계산해 `user://3dfreeland_cache/glb_verify/<id>.json`에
   기록합니다. 이후 재사용·재다운로드 때는 그 해시와 대조합니다.

이미 `res://assets/3dfreeland/<id>.glb`가 검증을 통과하면 다시 내려받지 않습니다.

## 사용법

1. 독 상단 **새로고침**을 누르거나(최초 1회 자동) 검색어·분류를 고릅니다.
2. 목록에서 에셋을 선택하면 아래에 썸네일·규격·라이선스가 표시됩니다.
3. 3D 씬(`Node3D` 루트)을 연 상태에서 **원클릭 임포트 (GLB → 씬 배치)** 를 누릅니다.
4. GLB가 `res://assets/3dfreeland/<id>.glb`에 저장되고, 씬 루트(또는 선택한 노드 위치)에
   `3DFreeland_<id>` `Node3D` 홀더가 추가됩니다. 에디터 리소스 임포트가 끝날 때까지 최대 20초 기다립니다.

## 폴더 구조

```
addons/3dfreeland/
  plugin.cfg       플러그인 등록 정보 (에디터 플러그인)
  plugin.gd        EditorPlugin — 독 추가/제거, UndoRedo 관리자 연결
  dock.tscn        독 씬 (dock.gd가 붙은 전체 채움 Control)
  dock.gd          독 UI: 검색·분류·정렬·썸네일·메타·라이선스·원클릭 임포트
  api_client.gd    카탈로그 로드/캐시, 검색, 썸네일, GLB 다운로드·크기/SHA-256 검증
  importer.gd      GLB 씬 배치: AABB 계산, 바닥 y=0 정렬, 메타데이터 기록
  README.md        이 문서
```

## 검증

`godot-addon/tests/run_headless_tests.py`가 zip을 임시 Godot 프로젝트에 풀어
① 기능 테스트(GDScript, headless)와 ② 에디터 통합 테스트(플러그인 활성화 후 `--headless --editor`)를 실행합니다.

```bash
python3 godot-addon/build_zip.py --out dist/3dfreeland_godot_addon.zip
python3 godot-addon/tests/run_headless_tests.py \
  --godot /path/to/Godot_v4.8-stable_linux.x86_64 \
  --zip dist/3dfreeland_godot_addon.zip \
  --workdir /tmp/df_godot_test
```

검증 항목: 4개 스크립트 파싱 → zip 구조·필수 파일 → JSON 파싱(오류 입력 거부) →
실시간 `api/v1/assets.json` 로드 → `user://` 캐시 기록 → 오프라인/네트워크 실패 시 캐시 폴백 →
한/영 키워드·다중 토큰·카테고리(영/한)·정렬(삼각형·최신)·limit 검색 → 에셋 요약·GLB 소스 선택 →
썸네일 다운로드·캐시 → Release GLB 다운로드·크기/SHA-256 검증·캐시 재사용·오류 검출 →
web GLB 다운로드·크기 검증·SHA-256 기록 → GLTFDocument 로드 → 홀더 배치(바닥 y=0, 중심 x/z=0, 메타데이터) →
에디터에서 플러그인 활성화·독 UI 생성·실시간 카탈로그 로드.

실제 실행 결과 (Godot **4.8-stable**, **4.3-stable** 두 버전 모두 통과):

- 기능 테스트 **53/53 통과**: 실시간 카탈로그 274종 로드(114~129 ms) · 캐시 1,681,033 B ·
  `소파` 4건 / `sofa` 3건 / `CNC` 4건 · 카테고리 `furniture`=`가구` 37종 · 삼각형 정렬 단조성 ·
  썸네일 1100×770(89 KB) 캐시 · Release GLB `three-door-oak-wardrobe` 1,380,940 B
  SHA-256 `b32eeb7a…` 검증 · 잘못된 크기/SHA 거부 · web GLB `hp-kitchen-dining-fork` 508,976 B
  크기 검증 + SHA-256 기록 · 바닥 `min_y=0.00000` · 중심 `cx=0.00000 cz=0.00000` · 메타 18키.
- 에디터 통합 테스트 **9/9 통과**: 플러그인 활성화 → 독 UI 생성 → 실시간 카탈로그 274종 로드 →
  새 GLB를 `res://assets/3dfreeland/`에 저장 → `EditorFileSystem.scan()` 자동 임포트(6.5~6.9초) →
  `PackedScene` 로드 → `Importer.build_holder` → 편집 중인 3D 씬에 추가 → 씬 저장·재로드 후
  `df_asset_id` 메타 유지 확인. 스크립트 오류 0.

## 라이선스

플러그인 코드: MIT ([`LICENSE-CODE`](https://github.com/rjswnto789-sketch/3dfreeland-assets/blob/main/LICENSE-CODE)) ·
불러오는 3D 에셋: CC BY 4.0 (출처: 3DFreeland — https://hanpan-rest-arcade.blogspot.com/).
