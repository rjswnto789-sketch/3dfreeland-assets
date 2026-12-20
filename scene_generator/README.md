# 3DFreeland AI Scene Generator (`scene_generator/`)

자연어 한 줄 → **3DFreeland 카탈로그 에셋 자동 검색·선정 → 충돌 회피 배치 → 절차적 환경 → 실제 `.glb` + 배치 매니페스트 `.json`**.
외부 유료 AI API 없음 · 비용 0원 · 의존성 0 (Python 표준 라이브러리 / 브라우저 Three.js).

- 브라우저 3D 미리보기 + 원클릭 GLB: <https://hanpan-rest-arcade.blogspot.com/p/ai-scene-generator.html>
- MCP 도구: `generate_3d_scene` (Python MCP 서버 v2.1.0) · REST `POST /api/v1/scene` · CLI `3dfreeland_mcp_server.py scene "…"`
- Python SDK: `df.generate_scene("중세 마을, 우물과 대장간, 나무 4그루", output_path="scene.glb")`

## 구성

| 파일 | 내용 |
| --- | --- |
| `scene_generator.py` | Python 엔진 (단일 파일, 표준 라이브러리만) — 파싱·선정·배치·절차적 생성·GLB 병합 writer·CLI |
| `scene_generator.mjs` | JS 트윈 엔진 (브라우저·Node ESM, 의존성 0) — Python과 동일 결과(패리티 테스트) |
| `pack/` | 브라우저 raw 로딩용 씬 LOD 팩 112종 (`pack.json` + `<id>.glb`). 원본 풀퀄은 카탈로그/Release 그대로 |
| `build_pack.py` | pack 생성기 — `api/v1/assets.json`의 web GLB를 받아 경량 LOD로 파생 (Draco는 `tools/decode_draco.mjs`로 디코드) |
| `tools/decode_draco.mjs` | `KHR_draco_mesh_compression` GLB → 일반 glTF 변환 (Node + `npm i draco3d`) |
| `tests/test_scene_generator.py` | Python 단위 테스트 9종 (GLB 검증·충돌 검사·패리티 포함) |
| `tests/test_scene_generator.mjs` | JS 단위 테스트 6종 (`--dump`로 Python 패리티 검증용 다이제스트 출력) |

## 지원 프리셋 + 자유 자연어

| 프리셋 id | 이름 | 절차적 환경 |
| --- | --- | --- |
| `medieval-village` | 중세 마을 | 잔디 광장·석조 광장·십자 흙길·담장(길 입구 갭) |
| `future-city` | 미래 도시 | 아스팔트 도로망·차선·횡단보도·인도 |
| `zombie-survival-map` | 좀비 생존게임 맵 | 흙바닥·균열 도로·말뚝 목책(문 갭)·내부 자갈·스폰 패드 |
| `space-station` | 우주정거장 | 원형 메탈 플랫폼·글로우 링·4방향 통로·격벽 13조각 |
| `forest-river` | 숲과 강 자연환경 | 잔디·강(물·하상·제방)·징검다리·흙길·숲 공터 |
| `apartment-interior` | 실사형 아파트 내부 | 마루 플랭크·벽 4면(문 갭·창 3개)·문틀·걸레받이·러그 |
| `freeform` | 자유 구성 | 지면(잔디/모래/눈) + 길 + 경계석 |

- **수정자**: 밤/노을/낮 (`night`/`dusk`/`day`), 비/눈/안개, `크게`/`작게`, `조밀`/`여유`, 사막/해변(`sand`), 겨울/눈(`snow`)
- **자유 키워드**: `우물`, `나무 4그루`, `소파`, `책장`, `충전소`, `모닥불`, `에어록`, `다리`, `수정` … (30+ 키워드 그룹, 한/영)
- **결정성**: 같은 프롬프트 + 같은 `seed` → 같은 장면 (mulberry32, Python·JS 비트 동일)

## CLI

```bash
python3 scene_generator/scene_generator.py "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루" \
  --out scene.glb --manifest scene.manifest.json --seed 42 --max-assets 18
```

## Python 사용

```python
import scene_generator.scene_generator as sg
res = sg.generate_scene("우주정거장, 동력 코어와 에어록", {"seed": 99, "max_assets": 16, "only_pack": True}, include_glb=True)
open("scene.glb", "wb").write(res["glb"])
print(res["manifest"]["stats"])
```

## 좌표계·규격

- glTF/Three.js **Y-up** · 미터 · 바닥 `y = 0` (Blender Z-up의 z=0) · `rotation_y_deg`는 +Y축 회전
- 카탈로그 `dimensions_m.x`(너비)·`y`(깊이)·`z`(높이)로 AABB 충돌 검사(마진 0.35~1.0 m), 배치 후 겹침 0
- 매니페스트: `schema 3dfreeland.scene-generator/1.0` — `assets[]`(id·역할·위치·회전·치수·라이선스·카탈로그 링크), `procedural[]`(박스/실린더·색·재질), `environment`, `stats`, `license`, `attribution`
- GLB: 절차적 메시 + 에셋 GLB 병합(노드 `Asset__<role>__<id>`, `extras`에 asset_id·license·attribution), 루트 scene `extras`에 프롬프트·시드·라이선스 요약

## pack 재생성 (선택)

```bash
# Drako 자산은 Node + draco3d 필요: mkdir -p <dir> && cd <dir> && npm i draco3d && cp tools/decode_draco.mjs <dir>/
DF_DRACO_NODE_MODULES=<dir> python3 scene_generator/build_pack.py --workers 4
```

pack은 파생 LOD입니다(≤ 4,800 tris, ≤ 384 px 텍스처). 원본 2K PBR 풀퀄 에셋은 `api/v1/assets.json`의 카탈로그 페이지·GitHub Releases에서 그대로 내려받습니다. 라이선스는 원본과 동일(CC BY 4.0 등)이며 출처 표기는 `3DFreeland — https://hanpan-rest-arcade.blogspot.com/`.

## 테스트

```bash
python3 scene_generator/tests/test_scene_generator.py     # 9 tests (GLB·패리티 포함)
node    scene_generator/tests/test_scene_generator.mjs    # 6 tests
python3 mcp/python/test_mcp_server.py                     # 12 tests (generate_3d_scene 포함)
```
