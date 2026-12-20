# dotnet_harness — Unity 없이 패키지 C# 컴파일 · 로직 테스트

Unity 에디터 바이너리 없이도 패키지 소스가 **C# 9(Roslyn, `-warn:4`)로 경고 0에 컴파일되는지**와
catalog/검색/요약/파일 검증 같은 순수 로직을 검증하는 하네스입니다. (배포 패키지에는 포함되지 않습니다.)

- `unity_stubs.cs` — 패키지가 쓰는 UnityEngine / UnityEditor(IMGUI, EditorWindow, AssetDatabase,
  UnityWebRequest, PackageManager …) API 시그니처만 담은 컴파일 전용 스텁 (런타임 동작 없음)
- `Program.cs` — 실카탈로그 로직 테스트 (JSON 파서, 274종 카탈로그, 검색/정렬/카테고리, 요약, GLB/OBJ 후보,
  포맷 판정, SHA-256·크기 불일치 거부, web GLB 기록 해시, TEXTURE_2K ZIP 이미지 추출, 썸네일 JPEG 미러)
- `run_harness.sh` — Roslyn 컴파일 + 테스트 실행

```bash
# .NET SDK 8+ 필요 (NuGet 복원 없음)
unity-package/tests/dotnet_harness/run_harness.sh
DOTNET_EXE=/path/to/dotnet unity-package/tests/dotnet_harness/run_harness.sh

# 선택: 실제 Release 파일로 검증 테스트까지
DF_FIXTURE_MTL=/path/to/furniture-14-wine-cellar-cabinet-oak.mtl \
DF_FIXTURE_ZIP=/path/to/furniture-14-wine-cellar-cabinet-oak_textures_2k.zip \
unity-package/tests/dotnet_harness/run_harness.sh
```

최근 결과: **59/59 통과** (`-warn:4` 경고 0). 실제 Unity 에디터에서의 창 렌더링·glTFast 임포트는
이 하네스가 아니라 Unity 에디터에서 확인해야 합니다.
