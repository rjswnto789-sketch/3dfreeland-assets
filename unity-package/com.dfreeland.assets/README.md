# 3DFreeland Free 3D Assets — Unity 에디터 플러그인 (UPM · `.unitypackage`)

Unity 에디터 창(**Window > 3DFreeland > Asset Browser**)에서 3DFreeland의 무료 CC BY 4.0 3D 에셋을
검색하고 **원클릭으로 현재 열린 씬에 배치**하는 무료 에디터 플러그인입니다.

- 카탈로그: [`api/v1/assets.json`](https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json) (실시간 조회, 274종)
- 오프라인 캐시: `Library/3DFreelandCache/` (카탈로그 · 썸네일 · 다운로드 임시 파일 · SHA-256 검증 기록)
- 저장 위치: `Assets/3DFreeland/<id>.glb` (GLB) / `Assets/3DFreeland/<id>/` (OBJ + MTL + 2K 텍스처)
- 최소 Unity 버전: **2021.3 LTS** (Unity 2022.3 · Unity 6 포함). GLB 임포트에는 **glTFast**(`com.unity.cloud.gltfast`)가
  필요하며, 미설치 시 **OBJ + MTL 폴백**으로 Unity 기본 임포터가 임포트합니다.
- 플러그인 코드: MIT · 불러오는 3D 에셋: CC BY 4.0 (출처: 3DFreeland)

## 설치 (하나만 선택)

### 방법 A — UPM git URL (가장 간단)

Package Manager(**Window > Package Manager**) → **+** → **Add package from git URL...** 에 입력:

```
https://github.com/rjswnto789-sketch/3dfreeland-assets.git?path=/unity-package/com.dfreeland.assets#main
```

### 방법 B — UPM tarball

[Releases `unity-addon-v1.0.0`](https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/unity-addon-v1.0.0)에서
`com.dfreeland.assets-1.0.0.tgz`를 내려받아 Package Manager → **+** → **Add package from tarball...** 로 선택합니다.

### 방법 C — UPM 내장 패키지 (zip)

`3dfreeland_unity_package.zip`을 풀어 `com.dfreeland.assets/` 폴더를 프로젝트의
`<프로젝트>/Packages/com.dfreeland.assets/` 에 넣습니다.

### 방법 D — 레거시 `.unitypackage`

`3DFreelandAssetsUnity-1.0.0.unitypackage`를 **Assets > Import Package > Custom Package...** 로 임포트하면
`Assets/3DFreeland/` 아래에 설치됩니다.

> A~C(UPM) 와 D(`.unitypackage`)는 둘 중 하나만 설치하세요. 둘 다 설치하면 어셈블리 이름(`com.dfreeland.assets.Editor`)이 겹칩니다.

설치 후 메뉴 **Window > 3DFreeland > Asset Browser** 를 엽니다.

### glTFast (선택 · GLB 임포트용)

- 창 오른쪽 위 배지에 `glTFast 감지됨 / 미설치`가 표시됩니다.
- 미설치 상태에서 GLB를 임포트하면 창에서 **glTFast 설치**(`com.unity.cloud.gltfast`를 Package Manager로 추가) ·
  **OBJ 폴백으로 임포트** · **GLB 파일만 저장** 중에 고를 수 있습니다.
- 감지는 리플렉션(`GLTFast.GltfImport` 타입 탐색)으로 하므로 패키지 의존성이 없고, glTFast 없이도 플러그인이 동작합니다.

## 기능

| 기능 | 내용 |
| --- | --- |
| **검색** | 키워드 한/영(예: `소파`, `sofa`, `CNC 밀링`, 다중 단어 AND), 카테고리 필터(전체·가구·소품·건축·건축·도시·자연·게임 소품·SF·캐릭터·동물), 정렬(관련도순 · 삼각형 적은/많은 순 · 이름순 · 품질 점수순 · 최신순) — 입력 즉시 실시간 검색 |
| **실시간 + 오프라인 캐시** | 첫 실행·**새로고침** 시 `api/v1/assets.json`을 내려받아 `Library/3DFreelandCache/assets.json`(+`assets.meta.json`)에 저장. **오프라인 캐시만** 토글 또는 네트워크 실패 시 캐시로 동작 |
| **에셋 정보** | 썸네일, 한/영 제목, 분류, **삼각형**·메시·재질 수, **크기(m, 가로×깊이×높이)**, 텍스처 해상도·세트 수, 포맷, 품질 점수, 갱신일 |
| **라이선스·출처** | `CC BY 4.0 — 상업 이용·개작·재배포 가능, 출처 표시 필요` · 제작 최건주 (3DFreeland) · 출처 3DFreeland · **라이선스 전문** · **3DFreeland 에셋 페이지 열기** · **출처 문구 복사**(CC BY 4.0 크레딧 한 줄을 클립보드로) |
| **원클릭 임포트** | 다운로드(**바이트 크기 + SHA-256 검증**) → `Assets/3DFreeland/` 저장 → `AssetDatabase.Refresh()` → 현재 씬에 `3DFreeland_<id>` 홀더로 배치 |
| **GLB (glTFast)** | GitHub Releases 원본 GLB(120종: 카탈로그 `bytes`·`sha256` 검증) 또는 사이트 web GLB(나머지: `specs.web_glb_bytes` 크기 검증 + 첫 다운로드 SHA-256을 `Library/3DFreelandCache/verify/<id>.json`에 기록해 재검증) |
| **OBJ 폴백** | Release의 `OBJ + MTL + TEXTURE_2K ZIP`을 내려받아 크기·SHA-256 검증 → `Assets/3DFreeland/<id>/`에 OBJ·MTL·2K 텍스처(jpg/png 50장) 압축 해제 → Unity 기본 ModelImporter로 임포트 |
| **바닥 y=0 정렬** | 에셋 바운딩 박스의 최저점을 **배치점 y**에, 가로·세로 중심을 **배치점 x/z**에 맞춤(각각 토글, 끄면 원본 원점 유지) |
| **배치 위치** | 월드 원점(기본) 또는 **선택한 오브젝트 위치** |
| **메타데이터** | 배치된 홀더에 `DFreelandMetadata` 컴포넌트: `assetId`, `titleKo`, `titleEn`, `categoryId`, `categoryKo`, `triangles`, `dimensionsMeters`, `textureResolution`, `licenseId`, `licenseUrl`, `author`, `attribution`, `sourceUrl`, `importFormat`, `assetPath`, `fileSha256`, `fileBytes`, `downloadSource`, `importedAt`, `addonVersion`, `floorAligned` + `GetAttributionText()` |
| **Undo/Redo** | 배치는 `Ctrl+Z`(Undo)로 되돌릴 수 있음 (`Undo.RegisterCreatedObjectUndo`) |
| **재사용** | `Assets/3DFreeland/`에 이미 검증을 통과한 파일이 있으면 다시 내려받지 않습니다 |
| **취소** | 진행 중 임포트를 **취소** 버튼으로 중단(임시 파일 정리) |

### GLB / OBJ 선택 규칙

| 모드 | glTFast 설치됨 | glTFast 미설치 |
| --- | --- | --- |
| **자동** | GLB | OBJ가 있으면 OBJ 폴백, GLB만 있으면 GLB(파일 저장 후 glTFast 안내) |
| **GLB (glTFast 필요)** | GLB | GLB 파일을 검증·저장하고 glTFast 설치 안내(대화상자에서 설치·OBJ 대체·저장만 선택) |
| **OBJ + MTL (폴백)** | OBJ(없으면 GLB) | OBJ |

- GitHub 원본 Release가 있는 에셋(120종)은 GLB·OBJ·MTL·TEXTURE_2K가 모두 있고, 커뮤니티·웹 전용 에셋(154종)은 GLB만 있습니다.
- OBJ 폴백은 MTL이 참조하는 텍스처 파일명(`*_alb.jpg`, `*_nrm.jpg` 등)을 TEXTURE_2K ZIP에서 같은 폴더로 풀어 Unity가 재질을 연결하게 합니다.

### 썸네일

Unity의 `Texture2D.LoadImage`는 PNG/JPG/EXR만 디코딩하고 사이트 미리보기(`preview.image_url`)는 WebP이므로,
저장소에 에셋별 **JPEG 미러**(`catalog/thumbs-jpg/<id>.jpg`, 560px·80% 품질, 274종 약 5.8 MB)를 두고
`https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/catalog/thumbs-jpg/<id>.jpg`에서 받아
`Library/3DFreelandCache/thumbs/<id>.jpg`에 캐시합니다. 새 에셋을 추가했다면
`python3 unity-package/build_thumbs.py`로 썸네일을 만들면 됩니다(있는 파일은 건너뜀).

## 사용법

1. **Window > 3DFreeland > Asset Browser** 를 엽니다. 카탈로그(274종)가 자동으로 로드됩니다(캐시가 있으면 즉시 표시 후 갱신).
2. 검색어(한/영)·카테고리·정렬을 고르고 왼쪽 목록에서 에셋을 선택합니다.
3. 썸네일·규격·라이선스·출처·설명을 확인하고, 필요하면 **출처 문구 복사**로 크레딧을 복사합니다.
4. 임포트 옵션(포맷 · 바닥 y=0 정렬 · 중심 맞춤 · 선택한 오브젝트 위치)을 확인하고
   **원클릭 임포트 (GLB → 씬 배치)** 또는 **(OBJ → 씬 배치)** 를 누릅니다.
5. 모델이 `3DFreeland_<id>` 홀더로 현재 씬에 추가되고 `DFreelandMetadata`에 출처가 기록됩니다.
   창 아래 결과 상자에서 **씬에서 선택** · **폴더에서 보기**를 누를 수 있습니다.

## 폴더 구조

```
com.dfreeland.assets/                      UPM 패키지 루트
  package.json                             패키지 등록 정보 (com.dfreeland.assets 1.0.0, unity 2021.3)
  README.md                                이 문서
  CHANGELOG.md
  Editor/
    com.dfreeland.assets.Editor.asmdef     Editor 전용 어셈블리 (Runtime 참조)
    DFreelandBrowserWindow.cs              Window > 3DFreeland > Asset Browser (검색·목록·상세·임포트 UI)
    DFreelandApiClient.cs                  카탈로그 로드/캐시, 검색, GLB·OBJ 후보 선택, SHA-256, 비동기 요청
    DFreelandImporter.cs                   포맷 판정, 다운로드·검증, glTFast 감지/설치, OBJ 폴백, 씬 배치
    DFreelandJson.cs                       의존성 없는 JSON 파서/직렬화기
  Runtime/
    com.dfreeland.assets.Runtime.asmdef    모든 플랫폼(씬에 남는 컴포넌트가 빌드에서도 컴파일되도록)
    DFreelandMetadata.cs                   배치된 에셋의 출처·라이선스 컴포넌트 (MonoBehaviour)
```

### 캐시 · 저장 위치

```
Library/3DFreelandCache/
  assets.json            오프라인 카탈로그 캐시
  assets.meta.json       fetched_at · count · addon_version
  thumbs/<id>.jpg        썸네일 캐시
  downloads/*.part       다운로드 임시 파일 (완료 시 이동·삭제)
  verify/<id>.json       web GLB SHA-256 기록 (source=web_glb)

Assets/3DFreeland/
  <id>.glb                           GLB 임포트 결과
  <id>/<id>.obj, <id>.mtl, *.jpg     OBJ 폴백 임포트 결과 (+2K 텍스처)
```

## 검증

```bash
python3 unity-package/build_zip.py                                   # zip · tgz · .unitypackage · SHA256SUMS
python3 unity-package/tests/validate_unity_package.py \
    --run-dotnet-tests /path/to/dotnet                               # 정적 검증 + Roslyn 컴파일 + 로직 테스트
```

- **패키징 검증**: zip(UPM 폴더)·tgz(`package/` 루트)·`.unitypackage`(GUID별 `asset`/`asset.meta`/`pathname`,
  `Assets/3DFreeland/` 경로) 내용이 패키지 소스와 바이트 단위로 일치, `SHA256SUMS_unity.txt` 일치.
- **C# 구문**: `tree-sitter-c-sharp`로 5개 `.cs` 파일 파싱 오류 0.
- **C# 9 컴파일**: Roslyn(`csc`, `-langversion:9.0 -warn:4`, 경고 0)으로 UnityEngine/UnityEditor API 스텁에 대해
  패키지 소스 전체를 컴파일.
- **로직 테스트 59/59 통과** (`unity-package/tests/dotnet_harness/`): JSON 파싱/오류 거부/직렬화 · 실제 `api/v1/assets.json`
  274종 파싱(약 50ms) · 카테고리 8종 합계 274 · 검색 `소파` 4 · `sofa` 3 · `CNC` 4 · 다중 토큰 AND · 카테고리(영/한) 37 ·
  정렬(삼각형 오름/내림 단조, 최신, limit) · 요약 필드(삼각형 116,974 · 2.5×0.81×2.734 m · 품질 97 · CC BY 4.0) ·
  GLB 후보(Release 원본 sha256 / web GLB 크기) · OBJ+MTL+TEXTURE_2K 후보 · 포맷 판정 9경우 · 메타데이터 출처 문구 ·
  실제 MTL SHA-256 검증 일치 · 크기/해시 불일치 거부 · web GLB 기록 해시 검증 · 실제 TEXTURE_2K ZIP에서 JPG 50장 추출 ·
  썸네일 274장 JPEG 헤더/전 에셋 존재 확인.
- 빌드 환경에 Unity 에디터 바이너리가 없어 **실제 에디터 실행(창 렌더링·glTFast 임포트) 검증은 포함하지 않았습니다.**
  위 컴파일은 Unity 2021.3 API 시그니처를 따른 스텁을 대상으로 한 정적 검증입니다.

## 라이선스

플러그인 코드: MIT ([`LICENSE-CODE`](https://github.com/rjswnto789-sketch/3dfreeland-assets/blob/main/LICENSE-CODE)) ·
불러오는 3D 에셋: CC BY 4.0 (출처: 3DFreeland — https://hanpan-rest-arcade.blogspot.com/).
