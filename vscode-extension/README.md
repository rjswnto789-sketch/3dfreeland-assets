# 3DFreeland Free 3D Assets — VS Code 확장 프로그램 v1.0.0

VS Code 안에서 3DFreeland의 무료 3D 에셋 **284종**(CC BY 4.0)을 검색하고, **Three.js로 바로 3D 미리보기** 하고, **워크스페이스에 원클릭 다운로드**(GLB · OBJ+MTL+2K 텍스처 · STL 등)한 뒤, **Three.js / React Three Fiber / Babylon.js / A-Frame / HTML `<model-viewer>` 코드를 CC BY 4.0 출처 주석과 함께 바로 삽입**하는 무료 확장 프로그램입니다.

- 저장소: <https://github.com/rjswnto789-sketch/3dfreeland-assets>
- Release: <https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/vscode-addon-v1.0.0>
- 카탈로그 API: <https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json>
- 코드 라이선스: MIT · 3D 에셋: CC BY 4.0 (출처: 3DFreeland · 최건주)
- 의존성 0 (npm 패키지 없음) · VS Code **1.85 이상**

## 설치

1. [Releases `vscode-addon-v1.0.0`](https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/vscode-addon-v1.0.0)에서 `3dfreeland_vscode_extension-1.0.0.vsix`를 내려받습니다.
2. VS Code에서 **Extensions(확장) 보기 > … > Install from VSIX...** 로 선택하거나, 터미널에서:
   ```bash
   code --install-extension 3dfreeland_vscode_extension-1.0.0.vsix
   ```
3. SHA-256은 Release의 `SHA256SUMS_vscode.txt`에 있습니다.

> 마켓플레이스에는 아직 게시하지 않았습니다. VSIX 파일로 바로 설치합니다.

## 사용법

- **명령 팔레트** (`Ctrl+Shift+P` / `Cmd+Shift+P`): `3DFreeland: Open Asset Browser`
- **활동 막대(Activity Bar)** 의 **3DFreeland** 아이콘 → **3D Assets** 사이드바 (같은 UI, 좁은 화면에 맞춰 자동 전환)
- **명령 팔레트**: `3DFreeland: Search Assets...` → 키워드 입력 → Quick Pick에서 에셋 선택 → 브라우저 패널에서 열림
- 편집기 우클릭 메뉴에도 **3DFreeland: Search Assets...**가 있습니다.
- **3DFreeland: Refresh Catalog** — `api/v1/assets.json`을 새로 받아 캐시 갱신

### 화면 구성

- **검색**: 한/영 키워드(공백으로 여러 단어 AND — 예: `소파`, `sofa`, `CNC 밀링`, `wine cellar`), 카테고리 8종, 정렬 6종(관련도 · 품질 점수 · 삼각형 많은/적은 순 · 이름 · 최신)
- **에셋 카드**: JPEG 썸네일(`catalog/thumbs-jpg/<id>.jpg`), 한/영 제목, 카테고리, 크기(m), 삼각형 수, Releases/웹 GLB 배지
- **상세 패널**: 큰 썸네일, 삼각형·메시·재질, 크기(가로×깊이×높이 m), 텍스처 해상도·세트, 포맷, 품질 점수, 설명, **CC BY 4.0 라이선스·출처**(복사 버튼, 에셋 페이지 열기)
- **포맷 선택**: 에셋마다 내려받을 수 있는 포맷만 표시됩니다.

## 주요 기능

### 1) 3D 미리보기 (three.js 벤더 포함 · 오프라인 동작)

**🧊 3D 미리보기** 버튼을 누르면 웹 배포 GLB(없으면 Release GLB)를 크기·SHA-256 검증 후 확장 저장소에 받아, 웹뷰 안에서 three.js `GLTFLoader` + `OrbitControls`로 실시간 렌더링합니다(드래그 회전 · 휠 확대 · 자동 회전, 바닥 그리드 자동 스케일, 모델 바닥 y=0 정렬). three.js r160(MIT)을 `media/vendor/three/`에 포함해 **인터넷 없이도 미리보기**가 동작합니다.

### 2) 원클릭 워크스페이스 다운로드

**포맷**을 고르고 **⬇ 워크스페이스에 다운로드**를 누르면 `<워크스페이스>/<downloadFolder>/<asset-id>/` 에 저장합니다(기본 `3dfreeland-assets`, 설정 `3dfreeland.downloadFolder`로 변경).

| 포맷 | 저장 파일 | 비고 |
| --- | --- | --- |
| **GLB** | `*.glb` | Release 원본 GLB(130종) 또는 웹 배포 GLB(151종). 3D 미리보기·코드 스니펫에 사용 |
| **OBJ** | `*.obj` + `*.mtl` + `TEXTURE_2K` 압축 해제(`*.jpg`) | 원본 130종. 텍스처는 OBJ와 같은 폴더에 풀고 zip은 삭제 |
| **STL** | `*.stl` | 지오메트리만 |
| glTF · BLEND · FBX · TEXTURE_2K · COMPLETE | 해당 파일 그대로 | Release 원본 130종 |

- 모든 다운로드는 카탈로그의 **바이트 크기 + SHA-256**과 대조하고, 불일치하면 저장하지 않고 오류를 표시합니다.
- 웹 배포 GLB(카탈로그에 해시 없음)는 `specs.web_glb_bytes`로 크기를 확인하고 첫 다운로드의 SHA-256을 확장 저장소 `verify/<id>.json`에 기록해 이후 내용 변경을 감지합니다.
- 검증된 파일이 이미 있으면 다시 받지 않고 캐시로 재사용합니다.
- 각 폴더에 **`ATTRIBUTION.txt`**(CC BY 4.0 출처 문구)와 **`dfreeland.json`**(에셋 ID·제목·라이선스·출처 URL·파일별 SHA-256·다운로드 시각)을 함께 저장합니다.
- 커뮤니티 에셋 3종은 카탈로그에 직접 링크가 없어 **에셋 페이지 열기**로 안내합니다.

### 3) 코드 스니펫 삽입 (CC BY 4.0 출처 주석 자동 포함)

**코드 스니펫** 프레임워크를 고르고 **⌨ 코드 스니펫 삽입**을 누르면 현재 편집기의 커서 위치에 모델 로딩 코드를 삽입합니다. 삽입 경로는 현재 파일 기준 **상대 경로**(예: `../3dfreeland-assets/<id>/<file>.glb`)로 자동 계산됩니다. 코드 상단에는 항상 다음 주석이 들어갑니다.

```js
// "대형 원목 와인 셀러 & 진열장" (Large Oak Wine Cellar Cabinet & Glass-Door Wine Display) — 3DFreeland
// Author: 최건주 (3DFreeland) · License: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/) — attribution required
// Source: https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/model/wine-cellar-cabinet-oak
```

| 프레임워크 | GLB | OBJ(+MTL) | STL | 내용 |
| --- | :---: | :---: | :---: | --- |
| **Three.js** (ES modules) | ✅ | ✅ | ✅ | `GLTFLoader` / `MTLLoader`+`OBJLoader` / `STLLoader`, 바닥 y=0 정렬 코드 포함 |
| **React Three Fiber** | ✅ | ✅ | ✅ | `useGLTF` / `useLoader(MTLLoader+OBJLoader)` / `useLoader(STLLoader)` 컴포넌트 |
| **Babylon.js** | ✅ | ✅ | ✅ | `BABYLON.SceneLoader.ImportMeshAsync` (+ OBJ/STL은 `@babylonjs/loaders`) |
| **A-Frame** | ✅ | ✅ | — | `<a-asset-item>`+`<a-gltf-model>` / `<a-obj-model>` |
| **HTML `<model-viewer>`** | ✅ | — | — | Google `model-viewer` 4.0 스크립트 + `<model-viewer>` 태그 |

- 지원하지 않는 조합(예: `<model-viewer>` + OBJ)은 삽입하지 않고 이유를 표시합니다.
- 아직 다운로드하지 않은 에셋은 기본 경로(`3dfreeland-assets/<id>/<file>`)로 삽입되고 경고를 표시합니다. 먼저 다운로드하면 실제 파일 경로에 맞춰집니다.
- 활성 편집기가 없으면 코드를 **새 문서(Untitled)** 로 열어 줍니다.

## 명령 · 설정

| 명령 | 설명 |
| --- | --- |
| `3DFreeland: Open Asset Browser` | 웹뷰 패널 열기 (에디터 옆 분할) |
| `3DFreeland: Search Assets...` | 키워드 입력 → Quick Pick → 패널에서 해당 에셋 선택 |
| `3DFreeland: Refresh Catalog` | 카탈로그 새로고침 |

| 설정 | 기본값 | 설명 |
| --- | --- | --- |
| `3dfreeland.downloadFolder` | `3dfreeland-assets` | 다운로드 폴더 (워크스페이스 루트 기준 상대 경로) |
| `3dfreeland.catalogUrl` | `https://raw.githubusercontent.com/…/api/v1/assets.json` | 카탈로그 JSON URL |

## 실시간 + 오프라인 캐시

- 카탈로그는 VS Code 확장 저장소(`globalStorageUri`)의 `catalog/assets.json` · `catalog/assets.meta.json`에 캐시합니다.
- 24시간이 지나면 자동으로 새로 받고, 네트워크 실패 시 오래된 캐시라도 함께 표시하며 오류를 안내합니다.
- 미리보기 GLB는 `preview/`, 검증 기록은 `verify/`에 저장합니다.

## 문제 해결

- **다운로드가 안 됨**: 먼저 **파일 > 폴더 열기**로 워크스페이스를 열어야 합니다. 다운로드는 워크스페이스 폴더 안에만 저장합니다.
- **3D 미리보기가 안 보임**: 웹뷰에서 WebGL을 사용할 수 없으면(원격 GPU 차단 등) 미리보기만 실패하고 다운로드·스니펫은 정상 동작합니다.
- **스니펫 경로가 다름**: 먼저 [워크스페이스에 다운로드]를 누른 뒤 스니펫을 삽입하세요. 다운로드 폴더 설정을 바꿨다면 그 경로 기준으로 계산됩니다.
- **큰 모델이 느림**: 원본 고밀도(10만~20만 삼각형) GLB를 그대로 받습니다. 웹뷰 미리보기는 웹 배포용 경량 GLB를 사용합니다.

## 파일 구성

| 경로 | 내용 |
| --- | --- |
| `package.json` | 확장 매니페스트 (명령 3개 · Activity Bar 뷰 1개 · 설정 2개 · 의존성 없음) |
| `extension.js` | 활성화, 카탈로그 캐시, 웹뷰 HTML/CSP, 메시지 처리(다운로드·미리보기·스니펫·Quick Pick) |
| `lib/catalog.js` | 카탈로그 파싱, 한/영 검색·정렬, 요약, 다운로드 포맷 목록 |
| `lib/downloader.js` | HTTPS 다운로드(리다이렉트 추적), 크기·SHA-256 검증, ZIP 해제(경로 이탈 차단), `ATTRIBUTION.txt`·`dfreeland.json` |
| `lib/snippets.js` | Three.js · React Three Fiber · Babylon.js · A-Frame · `<model-viewer>` 코드 생성 + 출처 주석 |
| `media/browser.html` · `browser.css` · `browser.js` | 웹뷰 UI (VS Code 메시지 프로토콜) |
| `media/preview3d.js` + `media/vendor/three/` | three.js r160(MIT) + GLTFLoader · OrbitControls · BufferGeometryUtils (상대 import로 패치, `LICENSE` 포함) |
| `media/icon.png` · `icon.svg` | 아이콘 |
| `build_vsix.mjs` | `@vscode/vsce`로 VSIX 패키징 + `SHA256SUMS_vscode.txt` |
| `tests/test_core.mjs` | 카탈로그·스니펫·다운로더 테스트 16개 (실카탈로그 284종 + 로컬 HTTP 서버) |
| `tests/test_extension.mjs` | 확장 로직 테스트 11개 (가짜 `vscode` 모듈) |
| `tests/validate_vscode_extension.py` | 정적 검사 + VSIX 검증 |

## 검증

- **Node 단위 테스트 27/27 통과** (`node --test tests/test_core.mjs tests/test_extension.mjs`)
  - 카탈로그 284종: 한/영 검색, 다중 토큰 AND, 카테고리·정렬 6종, 요약, 포맷 목록(OBJ 130 · GLB 281 · 직접 링크 3종 제외)
  - 스니펫 5개 프레임워크 × GLB/OBJ/STL, 출처 주석, 경로 변환·HTML 이스케이프, 미지원 조합 거부
  - 다운로더: 로컬 HTTP 서버(200·302·404), 크기/SHA-256 불일치 거부, OBJ+MTL+2K 텍스처 해제, 웹 GLB 해시 기록·변경 감지, 미리보기 캐시, ZIP 경로 이탈 차단
  - 확장: 활성화·명령 등록, 웹뷰 HTML/CSP, 카탈로그 네트워크→캐시 폴백, 미리보기 URI, 워크스페이스 다운로드(설정 폴더 포함), 상대 경로 스니펫 삽입(편집기/새 문서), Quick Pick 검색, 페이지 열기·폴더 열기
- **정적 검사 + VSIX 검증** (`python3 tests/validate_vscode_extension.py`): 구문 검사, 명령/설정/뷰 일치, CSP·리소스 경로, 메시지 타입 일치, 비밀정보 스캔, VSIX 내부 파일·매니페스트·바이트 일치·SHA-256.
- VS Code 실제 앱은 샌드박스에 없어 **UI 실행 자체는 미검증**이며, 웹뷰 메시지·확장 로직은 가짜 `vscode` 모듈로 검증했습니다.

## 라이선스

- 확장 프로그램 코드: MIT (`LICENSE`)
- `media/vendor/three/`: three.js r160 — MIT (`media/vendor/three/LICENSE`), `from 'three'` import를 상대 경로로 패치해 오프라인·CSP 환경에서 동작하도록 수정
- 3D 에셋: CC BY 4.0 — 출처 표시(최건주 · 3DFreeland, <https://hanpan-rest-arcade.blogspot.com/>) 시 상업 이용·개작·재배포 가능. 일부 참고 이미지 기반 에셋은 라이선스가 다르므로 UI에 표시되는 라이선스를 확인하세요.
