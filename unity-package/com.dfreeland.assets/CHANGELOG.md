# Changelog

## [1.0.0] — 2026-12-20

첫 릴리스 (Release `unity-addon-v1.0.0`).

### Added

- **Window > 3DFreeland > Asset Browser** 에디터 창 (Unity 2021.3+)
- 실시간 `api/v1/assets.json` 카탈로그 + `Library/3DFreelandCache/` 오프라인 캐시
- 한/영 키워드(AND) · 카테고리 · 정렬(관련도·삼각형·이름·품질·최신) 실시간 검색
- 썸네일(`catalog/thumbs-jpg/` JPEG 미러, `Library/3DFreelandCache/thumbs/` 캐시), 메타·삼각형·크기(m)·CC BY 4.0 라이선스·출처 표시
- **원클릭 임포트**
  - GLB: 다운로드 → 바이트 크기 + SHA-256 검증 → `Assets/3DFreeland/<id>.glb` → `AssetDatabase.Refresh()` → glTFast 임포트
  - glTFast 미설치 감지(리플렉션) + 창에서 `com.unity.cloud.gltfast` 설치 요청
  - OBJ 폴백: Release의 `OBJ + MTL + TEXTURE_2K ZIP` 검증·압축 해제 → Unity 기본 ModelImporter
  - 현재 씬에 `3DFreeland_<id>` 홀더로 배치, 바닥 y=0·중심 x/z 정렬, `DFreelandMetadata` 기록, Undo 지원, 취소 지원
- UPM 패키지(`com.dfreeland.assets`) · UPM tarball(`.tgz`) · 레거시 `.unitypackage` 배포
