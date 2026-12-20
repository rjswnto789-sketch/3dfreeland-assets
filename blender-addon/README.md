# 3DFreeland Free 3D Assets — Blender Add-on

Blender 4.x / 5.0에서 3DFreeland의 무료 CC BY 4.0 에셋을 검색하고 **원클릭으로 GLB 임포트**하는
N-패널 애드온입니다.

## 설치

1. Blender 실행 → **Edit > Preferences > Add-ons**
2. 오른쪽 위 드롭다운(⌄) → **Install from Disk...**
3. `3dfreeland_blender_addon.zip` 선택 (또는 단일 파일 `3dfreeland_blender_addon.py`)
4. 목록에서 **3DFreeland Free 3D Assets** 체크 → 활성화
5. 3D 뷰포트에서 **N** 키 → 사이드바 탭 **3DFreeland**

> 다운로드: GitHub Releases의 `tools-v1.0.0` 릴리스 자산
> `https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/tools-v1.0.0`

## 기능

- **실시간 검색**: `api/v1/assets.json`(274종 이상)에서 키워드(한글/영어, 다중 토큰 AND)와
  카테고리 필터로 검색. 정렬: 관련도 / 삼각형 적은 순 / 많은 순 / 이름 순.
- **오프라인 캐시**: 첫 새로고침 후 `assets.json`을 로컬 캐시에 저장. 네트워크가 없거나
  추가 기능에서 **오프라인 캐시만 사용**을 켜면 캐시로 동작.
- **썸네일·메타 표시**: 미리보기 이미지, 한/영 제목, 분류, 삼각형·메시·재질 수, 크기(m),
  텍스처 해상도·세트 수, 지원 포맷, 품질 점수, 갱신일.
- **라이선스 표시**: `CC BY 4.0 (상업 이용 가능, 출처 표시)` · 제작 최건주 (3DFreeland) ·
  출처 3DFreeland. 임포트된 루트 오브젝트의 Custom Properties에도
  `df_asset_id`, `df_asset_name`, `df_license`, `df_attribution`, `df_source_url`이 기록됩니다.
- **원클릭 GLB 임포트**:
  - 위치: **씬 원점 (0, 0, 0)** 또는 **3D 커서 위치**
  - 바닥 Z 정렬: 에셋 바운딩 박스의 최저점을 앵커 Z(원점이면 0)에 맞춤
  - 중심 정렬: 바운딩 박스 XY 중심을 앵커 XY에 배치
  - GitHub Release의 원본 GLB를 내려받아 **SHA-256·바이트 크기 검증** 후
    `<캐시>/glb/`에 저장(재임포트 시 재다운로드 없음)
- **에셋 페이지 열기**: 브라우저에서 모델 페이지로 이동.

## 설정 (Preferences > Add-ons > 3DFreeland Free 3D Assets)

| 항목 | 기본값 | 설명 |
| --- | --- | --- |
| API URL | `https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json` | 카탈로그 JSON 주소 (로컬 파일 경로도 가능) |
| 오프라인 캐시만 사용 | 꺼짐 | 네트워크 조회 없이 캐시만 읽음 |
| 네트워크 타임아웃(초) | 20 | API 요청 제한 시간 |
| 캐시 폴더 | (비움) | 비우면 Blender 사용자 설정 폴더의 `3dfreeland_cache` |

환경변수 `DF_ADDON_CACHE`가 있으면 캐시 폴더보다 우선합니다.

## 사용법

1. N-패널 **3DFreeland** 탭에서 **카탈로그 새로고침**을 누릅니다(최초 1회).
2. 검색어(예: `소파`, `coffee`, `CNC 밀링`)를 입력하거나 분류를 고르면 목록이 갱신됩니다.
3. 목록에서 에셋을 고르면 썸네일·규격·라이선스·임포트 버튼이 표시됩니다.
4. 위치(씬 원점/3D 커서)와 **바닥 Z 정렬**을 확인하고 **원클릭 임포트 (GLB)**를 누릅니다.

## 헤드리스 테스트 (Blender 5.0.1 `bpy`)

```bash
LD_LIBRARY_PATH=/workspace/.blenderdeps/root/usr/lib/x86_64-linux-gnu \
DF_ADDON_CACHE=/tmp/df_addon_cache \
/workspace/.venv-bpy/bin/python blender-addon/tests/test_addon_headless.py \
  --zip dist/3dfreeland_blender_addon.zip --report addon_report.json
```

검증 항목(11단계): zip 설치·활성화 → 패널/UIList/오퍼레이터/씬 속성 등록 → 실시간 API 로드
(274종) → 오프라인 캐시 폴백 → 키워드·카테고리·정렬·다중 토큰 검색 → 검색 오퍼레이터 →
메타·라이선스 요약 → 썸네일 다운로드 → 원점 임포트(z=0, XY 중심 0) → 3D 커서 임포트
(x=2.0, y=-1.5, z=0.75) → 비활성/재활성화 사이클.

실제 테스트 결과: 11/11 통과, `모던 3도어 원목 옷장`(6,320 삼각형, 37 메시) GLB 1,380,940 B
SHA-256 검증 후 임포트, 원점 임포트 bbox `[-0.915, -0.3355, 0.0] ~ [0.915, 0.3355, 2.2]`.

## 빌드

```bash
python3 blender-addon/build_zip.py --out dist/3dfreeland_blender_addon.zip
```

`3dfreeland_blender_addon/__init__.py` 구조의 zip과 단일 `.py`, `SHA256SUMS.txt`를 만듭니다.
Blender 4.0+의 레거시 애드온(`bl_info`) 형식이라 4.x·5.0 모두에서 Install from Disk로 설치됩니다.

## 라이선스

애드온 코드: MIT (`LICENSE-CODE`) · 불러오는 3D 에셋: CC BY 4.0 (출처: 3DFreeland)
