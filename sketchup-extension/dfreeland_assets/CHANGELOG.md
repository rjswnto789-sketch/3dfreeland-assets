# Changelog — 3DFreeland Free 3D Assets (SketchUp)

## 1.0.0 — 2026-12-20

- 첫 공개: `UI::HtmlDialog` 에셋 브라우저 (한/영 검색·카테고리·정렬 6종, JPEG 썸네일, 메타·CC BY 4.0 출처 표시)
- 실시간 `api/v1/assets.json` + `~/3DFreeland/cache/` 오프라인 캐시(24시간 후 자동 갱신)
- 원클릭 임포트: OBJ + MTL + `TEXTURE_2K` 압축 해제 → STL → GLB(SketchUp 2024+) → 통합 ZIP 자동 폴백
- 다운로드 크기 + SHA-256 검증, 웹 GLB는 첫 다운로드 해시 기록으로 변경 감지
- 바닥 z=0 · XY 중심 원점 배치, `AttributeDictionary("3DFreeland")`에 `df_asset_id`·`df_license`·`df_attribution` 등 기록
- 진행률·취소·캐시 폴더 열기·출처 문구 복사, Extensions 메뉴 + 툴바 아이콘
