# unreal-plugin — 3DFreeland Unreal Engine 5.x 에디터 플러그인

**Tools > 3DFreeland Asset Browser** 메뉴로 3DFreeland의 무료 3D 에셋을 검색하고 원클릭으로
현재 레벨에 배치하는 UE 5.1~5.5용 Python 전용 에디터 플러그인의 소스·빌드·검증 도구 모음입니다.
사용법은 [`DFreelandAssets/README.md`](DFreelandAssets/README.md)를 보세요.

```
unreal-plugin/
  DFreelandAssets/                 플러그인 소스 (그대로 <Project>/Plugins/에 복사)
    DFreelandAssets.uplugin        Content-only, EnabledByDefault, PythonScriptPlugin+EditorScriptingUtilities 자동 활성화
    README.md
    Content/Python/
      init_unreal.py               에디터 시작 시 Tools > 3DFreeland Asset Browser 메뉴 등록 (ToolMenus)
      dfreeland_api.py             카탈로그/캐시/검색/썸네일/다운로드/SHA-256 검증 (stdlib only, unreal 미import)
      dfreeland_importer.py        AssetImportTask 임포트 · FBX/OBJ 폴백 · z=0 배치 · 메타데이터
      dfreeland_browser.py         Qt → Tkinter → 로컬 Web UI(+CLI), ImportQueue, Slate tick 펌프
  build_zip.py                     → dist/3dfreeland_unreal_plugin.zip + SHA256SUMS_unreal.txt
  tests/
    unreal_stub.py                 가짜 unreal 모듈 (AssetImportTask, EditorAssetLibrary, ActorSubsystem, ToolMenus …)
    test_unreal_plugin.py          unittest 스위트 (90개)
    validate_unreal_plugin.py      정적 검증 + zip 패키징 검증 + 테스트 실행
  dist/                            빌드 산출물 (git 무시)
```

## 빌드 · 검증

```bash
python3 unreal-plugin/build_zip.py                     # → unreal-plugin/dist/{3dfreeland_unreal_plugin.zip,SHA256SUMS_unreal.txt}
python3 unreal-plugin/tests/validate_unreal_plugin.py  # 구문·구조·비밀정보 스캔·zip 일치·단위 테스트
python3 unreal-plugin/tests/test_unreal_plugin.py -v   # 단위 테스트만
```

`validate_unreal_plugin.py`는 ①플러그인 레이아웃·`.uplugin` JSON ②모든 `.py` AST 구문 검사
③구조 검사(메뉴 경로, API URL, `unreal` 지연 import, Web UI 토큰 보호, 비밀 토큰/개인정보 스캔)
④zip 내용이 소스와 바이트 일치 + `SHA256SUMS_unreal.txt` ⑤단위 테스트(가짜 `unreal` 하네스)를 확인합니다.

## 동작 요약

- **카탈로그**: `api/v1/assets.json` 실시간 조회 → `Saved/3DFreelandCache/assets.json` 오프라인 캐시, 300초 신선도 옵션
- **검색**: 한/영 키워드(AND)·카테고리(id/ko/en)·정렬 6종 — `unity-package`의 `Search()`와 동일한 점수/정렬 규칙
- **썸네일**: `catalog/thumbs-jpg/<id>.jpg` → `Saved/3DFreelandCache/thumbs/<id>.jpg`
- **다운로드**: Releases 원본 GLB(`bytes`+`sha256` 검증), web GLB(크기 대조 + 해시 기록), FBX/OBJ/TEXTURE_2K
- **임포트**: `AssetImportTask` → `/Game/3DFreeland/<id>/` → StaticMesh 수집 → 액터 스폰 →
  합산 바운딩 박스 바닥 z=0·XY 중심 맞춤 → 액터 태그·에셋 메타데이터 태그·JSON 사이드카 기록
- **UI**: Qt(PySide6/PySide2/QtPy/PyQt) 창 → Tkinter 창 → 127.0.0.1 전용 토큰 Web UI (표준 라이브러리)
  — 임포트 요청은 Slate post-tick 콜백이 게임 스레드에서 처리
