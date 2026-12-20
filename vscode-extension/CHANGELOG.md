# Changelog — 3DFreeland Free 3D Assets (VS Code)

## 1.0.0 — 2026-12-20

- 첫 공개: 사이드바(Activity Bar **3DFreeland** → 3D Assets) 및 명령 팔레트 **3DFreeland: Open Asset Browser** 웹뷰
- 한/영 키워드(AND)·카테고리·정렬 6종 검색, JPEG 썸네일, 메타·CC BY 4.0 출처 표시
- `api/v1/assets.json` 실시간 조회 + 확장 저장소 오프라인 캐시(24시간 후 자동 갱신)
- **3D 미리보기**: three.js(GLTFLoader + OrbitControls, 벤더 포함·오프라인 동작)로 GLB 실시간 회전·확대
- **원클릭 워크스페이스 다운로드**: GLB / OBJ+MTL+2K 텍스처 / STL / glTF ZIP / BLEND / FBX / TEXTURE_2K / 통합 ZIP, 바이트 크기·SHA-256 검증, `ATTRIBUTION.txt`·`dfreeland.json` 저장
- **코드 스니펫 삽입**: Three.js · React Three Fiber · Babylon.js · A-Frame · HTML `<model-viewer>` — 현재 파일 기준 상대 경로 + CC BY 4.0 출처 주석 자동 포함
- 명령 팔레트 **3DFreeland: Search Assets...** (Quick Pick) · **Refresh Catalog**
