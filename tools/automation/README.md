# 3DFreeland Automation Toolkit

3DFreeland 운영에서 반복되는 작업을 **하나의 CLI 파이프라인**으로 묶은 도구입니다.
무료 3D 에셋 배치(10종)가 등록된 직후 실행하면, 아래 결과물을 한 번에 만듭니다.

| 단계 | 출력 |
| --- | --- |
| `schema` | 모듈형 에셋 표준 스키마 JSON(규격·연결 지점·원점·축·재질·폴리곤·충돌·라이선스) + 검증 결과 |
| `meta` | 한/영 SEO 제목·설명·키워드, `3DModel` 개별 JSON-LD, 배치 `ItemList` + `FAQPage` JSON-LD |
| `sitemap` | `sitemap.xml` 생성/갱신 (한/영 `hreflang` alternate, 기존 URL 세트와 병합) |
| `post` | Blogger SEO 게시용 HTML 패키지(카드·표·영문 요약·FAQ·JSON-LD·게시 payload) |
| `promo` | 썸네일·포스터·Pinterest 핀 이미지/계획(JSON·CSV), X 5×2 콜라주·가중치 280 이내 본문·배치 CSV |
| `api` | `catalog/assets.json` → `api/v1/assets.json` 병합 동기화 (라이브 전용 필드 보존) |
| `media` | `tex2k` · `webp` · `webglb` · `build-asset`(p3lib) Blender 미디어 헬퍼 |

## 빠른 실행

저장소 루트에서:

```bash
# 최신 배치(릴리스 시각 기준 마지막 10종) 전체 드라이런 — 외부 게시 없음
python3 -m tools.automation pipeline --latest 10 \
  --previews-dir /path/to/renders/<배치폴더> \
  --batch-config tools/automation/examples/round14_hq11.json \
  --out dist/automation --dry-run

# 특정 에셋 ID들만
python3 -m tools.automation pipeline --ids id1,id2,id3 --out dist/automation --dry-run

# 또는 직접 실행
python3 tools/automation/dfauto.py --help
```

`--previews-dir`는 `<previews-dir>/<asset-id>/*미리보기.webp` 형태의 로컬 렌더 폴더입니다.
로컬 렌더가 없으면 API의 `preview.image_url`을 자동으로 내려받아 썸네일을 만듭니다.

### 개별 명령

```bash
python3 -m tools.automation schema   --latest 10 --out dist/schema
python3 -m tools.automation validate dist/schema
python3 -m tools.automation meta     --latest 10 --out dist/meta_pkg
python3 -m tools.automation sitemap  --all --post-url https://hanpan-rest-arcade.blogspot.com/2026/12/xxx.html --out dist/sitemap.xml
python3 -m tools.automation post     --latest 10 --batch-config tools/automation/examples/round14_hq11.json --out dist/post
python3 -m tools.automation promo    --latest 10 --previews-dir /path/renders --batch-config ... --out dist/promo
python3 -m tools.automation api      --catalog catalog/assets.json --api-in api/v1/assets.json --api-out dist/api_v1_assets.json

# Blender 미디어
python3 -m tools.automation tex2k --src path/tex --out path/tex2k --sets brass,steel_brushed
python3 -m tools.automation webp  --work .bpywork --out path/renders --key m1 --title "모델명" --detail "디테일" --slug asset-id
python3 -m tools.automation webglb --blend path/model.blend --out path/model.web.glb --draco
python3 -m tools.automation build-asset --script path/make_model.py --quick   # p3lib 번들 사용
```

`pipeline`은 모든 산출물과 함께 `pipeline_report.json`(단계별 결과·검사 항목)을 남기고,
하나라도 실패하면 종료 코드 1을 반환합니다.

## 배치 설정 파일 (`--batch-config`)

`examples/round14_hq11.json`은 11차 배치(round14)의 제목·검색 설명·키워드·FAQ·캡션·
해시태그를 그대로 옮긴 예시입니다. 값을 비우면 자동 생성됩니다(한/영 제목·설명·FAQ·캡션).

주요 키: `batch_no`, `batch_label`, `batch_key`, `post_slug`, `title`, `meta`, `en`,
`keywords`, `lead`, `faq`(`[[질문, 답]]`), `related_links`, `short_ko`, `short_en`,
`captions`, `first`, `hashtag`, `x_summary`, `x_hashtags`, `labels`.

## 표준 에셋 스키마 (`schema/<id>.json`)

| 섹션 | 내용 |
| --- | --- |
| `specs` | `dimensions_m`/`dimensions_mm`, `polygons`(triangles·meshes·materials), `materials`(PBR·texture_sets·pbr_maps·해상도) |
| `coordinate_system` | `up_axis: Z`, `forward_axis: -Y`, `right_axis: +X`, `gltf_up_axis: Y`, `origin: floor_center`, `floor_z_m: 0` |
| `attachment_points` | `origin_floor_center`, `top_center`, `front/back/left/right_center` + 사용자 정의 연결 지점(`--attachments` JSON) |
| `modular` | `pivot`, `grid_m`, `footprint_m`, `height_m`, `snap_point_names`, `tileable` |
| `collision` | `type: none`(정적 메시), 권장 `box`/`convex_hull` 치수·중심 |
| `license` | `id: CC BY 4.0`, URL, 상업 이용·재배포·수정 가능, 출처 표시 문구 |
| `source` / `download` | GitHub Release 태그·원본 9파일(SHA-256)·GLB 직링크·웹 GLB URL |

`validate`는 필수 필드, 축·단위, 치수 일관성(mm↔m), 연결 지점 좌표·법선, 라이선스 URL,
GLB 다운로드 URL 형식 등을 검사합니다.

## 기존 스크립트 재사용 매핑

| 원본 | 통합 위치 |
| --- | --- |
| `build_post.py` (round14_seo) | `blogger.py` (카드·표·영문 요약·FAQ·JSON-LD·도구 문단) |
| `build_promo21.py` (round14_seo) | `promo.py` (핀 계획·X 콜라주·가중치 280 본문·CSV) |
| `build_api.py` (agent-net) | `api_sync.py` (품질 점수·유스케이스 점수·API 스키마 병합) |
| `tex2k.py`, `webp_only.py`, `export_web_glb.py` | `media.py` / `media_bpy.py` |
| `p3lib.py` + `camlib`·`sfcommon`·`flib`·`nlib`·`nordlib`·`gwlib` | `assetlib/` + `build-asset` 명령 |

## API 게시(선택)

기본은 **배치 결과물 생성만** 하며 외부에 게시하지 않습니다. 자격 증명 환경변수를
설정하고 명시적으로 `--publish-pinterest` / `--publish-x` 플래그를 줄 때만 공식 API를 호출합니다.

- Pinterest API v5: `PINTEREST_ACCESS_TOKEN`, `PINTEREST_BOARD_ID`
- X API v2 + v1.1 media: `X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN`, `X_ACCESS_TOKEN_SECRET`
- Blogger: `post/<slug>.publish_payload.json` 사용 (Blogger API v3 `posts.insert` 형식)

## 테스트

```bash
python3 -m unittest tools.automation.tests.test_dryrun -v
```

11개 테스트가 파이프라인 드라이런(hq11 10종), 자동 생성 경로, 스키마 검증, 사이드맵 병합,
신규 에셋 API 추가, tex2k/webp/webglb, p3lib 번들 import를 검증합니다.
Blender가 필요 없는 항목은 샘플 파일이 없으면 자동으로 건너뜁니다.

## 환경

- Python 3.10+ (표준 라이브러리 + Pillow)
- `webglb`/`build-asset`은 `bpy`가 설치된 Python(`DF_BPY_PYTHON` 또는 `/workspace/.venv-bpy/bin/python`)을 사용합니다.
- 코드 라이선스: MIT (`LICENSE-CODE`) · 에셋은 CC BY 4.0
