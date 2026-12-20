# unity-package — 3DFreeland Unity 에디터 플러그인

`Window > 3DFreeland > Asset Browser` 로 3DFreeland의 무료 3D 에셋을 검색하고 원클릭으로 Unity 씬에
배치하는 에디터 플러그인의 소스 · 빌드 · 검증 도구 모음입니다. 사용법은
[`com.dfreeland.assets/README.md`](com.dfreeland.assets/README.md)를 보세요.

```
unity-package/
  com.dfreeland.assets/        UPM 패키지 소스 (그대로 git URL 설치 가능)
    package.json · README.md · CHANGELOG.md
    Editor/  DFreelandBrowserWindow.cs · DFreelandApiClient.cs · DFreelandImporter.cs · DFreelandJson.cs
             com.dfreeland.assets.Editor.asmdef
    Runtime/ DFreelandMetadata.cs · com.dfreeland.assets.Runtime.asmdef
  build_zip.py                 zip(UPM 폴더) · tgz(UPM tarball) · .unitypackage · SHA256SUMS 빌드
  build_thumbs.py              catalog/thumbs-jpg/*.jpg (Unity용 JPEG 썸네일 미러) 생성
  tests/
    validate_unity_package.py  정적 검증 + 패키징 검증 (+ 선택: .NET 하네스)
    dotnet_harness/            Roslyn C# 9 컴파일 + 로직 테스트 (Unity 불필요)
  dist/                        빌드 산출물 (git 무시)
```

## 빌드 · 검증

```bash
python3 unity-package/build_zip.py                 # → unity-package/dist/{zip,tgz,unitypackage,SHA256SUMS_unity.txt}
python3 unity-package/build_thumbs.py              # 새 에셋 썸네일만 추가 생성
python3 unity-package/tests/validate_unity_package.py
unity-package/tests/dotnet_harness/run_harness.sh  # .NET SDK 필요
```

`validate_unity_package.py`는 ①패키지 레이아웃·package.json·asmdef ②tree-sitter-c-sharp 구문 파싱
(ERROR/MISSING 0) ③구조 검사(MenuItem 경로, API URL, 캐시 경로, 리플렉션 glTFast 감지, Runtime에
UnityEditor 미참조, 비밀 토큰 스캔) ④zip/tgz/.unitypackage 내용이 소스와 바이트 일치 + SHA256SUMS
⑤(선택) `.NET` 하네스를 확인합니다.

## 썸네일 미러 (`catalog/thumbs-jpg/`)

Unity `Texture2D.LoadImage`는 WebP를 디코딩하지 못하므로, `api/v1/assets.json`의 `preview.image_url`
(WebP)을 560px JPEG 80%로 변환해 `catalog/thumbs-jpg/<id>.jpg`에 둡니다(현재 274장 · 약 5.8 MB,
`_manifest.json`에 id 목록). 플러그인은 이 경로에서 받아 `Library/3DFreelandCache/thumbs/`에 캐시합니다.
새 에셋을 공개한 뒤 `python3 unity-package/build_thumbs.py`(기존 파일은 건너뜀, `--force` 전체 재생성)만
실행하면 됩니다.
