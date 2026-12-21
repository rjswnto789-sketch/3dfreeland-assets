# 3DFreeland Open 3D Command Engine (`command_engine/`)

외부 AI 에이전트가 3DFreeland의 실제 3D 엔진을 **구조화된 JSON 명령 8종** 또는 **자연어 한 줄**로 직접 조작하는 공개 명령 계층입니다.
자체 거대 AI 모델이나 유료 API 없이, 기존 `sdk/js/geometry.mjs`(GLB/OBJ/STL 파서·라이터·최적화·변환)와 `scene_generator/scene_generator.mjs`(자연어 장면 계획)를 재사용합니다.
**Python 트윈**(`command_engine.py`, 표준 라이브러리만)과 **JS 트윈**(`command_engine.mjs`, Node 18+·브라우저·Cloudflare Worker)은 같은 명령을 같은 의미로 실행합니다.

- 브라우저 실행기(JSON 편집기 · 3D 미리보기 · 내보내기 · 동의 기반 공개 등록): <https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html>
- MCP 도구: `execute_3d_commands` (Python `mcp/python/3dfreeland_mcp_server.py` · Node `mcp/node/server.mjs` · Cloudflare Worker `mcp/worker/worker.js`, 서버 v2.2.0 · 도구 10종)
- REST: `POST /api/v1/commands` (로컬 `--http` 서버)
- 실행 예제·결과물: [`examples/command_engine/`](../examples/command_engine)

## 명령 (ops)

모든 명령은 `{"op": "...", ...}` 형식입니다. 프로젝트 JSON은 `{"name": "...", "commands": [ ... ]}` 또는 명령 배열이며, 문자열 하나만 보내면 자연어로 해석됩니다.

| op | 하는 일 | 주요 파라미터 |
| --- | --- | --- |
| `search` | 카탈로그 에셋 검색(한/영·태그·카테고리) | `query`, `limit`, `category`, `license`, `format`, `usecase`, `max_triangles`, `sort` |
| `create` | 기본 도형(`box`·`sphere`·`cylinder`·`cone`·`torus`·`plane`·`capsule`) 또는 카탈로그 에셋으로 엔티티 생성 | `shape`, `size`, `radius`, `height`, `radius_top`, `tube_radius`, `color`, `material`, `position`(바닥 기준), `rotation_y`, `scale`, `name` / `asset_id` 또는 `query` |
| `place` | 카탈로그 에셋 배치 — `position` 생략 시 AABB 충돌 회피 자동 배치 · `target`을 주면 기존 엔티티 이동 | `query`·`asset_id`, `position`, `rotation_y`, `scale`, `on_ground`, `margin`, `name`, `target` |
| `modify` | 위치·회전·스케일·재질/색상·표시 변경 | `target`(id/이름/`last`/`all`/`#n`), `position`, `rotation`[rx,ry,rz]도, `rotation_y`, `scale`, `rotate_by`, `move_by`, `relative`, `material`{color, metalness, roughness, opacity, emissive, name}, `color`, `visible`, `new_name` |
| `optimize` | 대상 전체의 삼각형 합을 기준으로 비율을 정해 버텍스 클러스터링 최적화 | `target`(all/scene/엔티티), `preset`(mobile-game·web·vr-ar·pc-game·archviz·render·3d-printing), `ratio`, `target_triangles`, `keep_textures` |
| `build_scene` | 자연어 → `scene_generator` 계획(프리셋 6종 + 자유 키워드) → 카탈로그 에셋 + 절차적 환경 엔티티 | `prompt`, `preset`, `seed`, `max_assets`, `only_pack`, `clear` |
| `save` | `.freeland` 프로젝트 JSON + Git 커밋 페이로드 + **명시적 동의(`consent.agreed=true`) 시에만** 커뮤니티 제출 JSON | `name`, `path`, `git`{path, message, branch, repo}, `consent`{agreed, statement, confirmed_by}, `publish`, `title`, `description`, `creator`, `license`, `submission_path` |
| `export` | 현재 엔티티로 실제 장면 파일 생성(GLB은 카탈로그 GLB·텍스처 병합) | `format`(glb·obj·stl), `filename`, `path`, `scene_name` |

- 좌표계: glTF **Y-up** · 미터 · 바닥 `y=0` · 회전은 `rotation_deg = [rx, ry, rz]` 오일러 도(deg, 쿼터니언 `q = qY·qX·qZ`). 기본 도형은 중심 원점 지오메트리이고 `create`의 `position`은 바닥(y) 기준으로 보정됩니다(`center:true`로 해제).
- 기본 도형·절차적 환경은 `CommandGlbBuilder`가 PBR 재질(baseColorFactor·metallic·roughness·alphaMode·emissive)과 노드 TRS로 씁니다. 카탈로그 에셋은 팩 GLB(`scene_generator/pack/`, 112종) → GitHub Release GLB → 웹 GLB 순서로 가져와 텍스처까지 병합합니다(웹 GLB는 Draco 압축이라 마지막 수단). `material` 재정의는 병합 시 해당 엔티티의 재질에 적용됩니다(color는 baseColorTexture를 대체, emissive·metalness·roughness·opacity는 재질 값 변경).
- 자연어 문자열은 `build_scene`으로 변환되며 "GLB로/OBJ로/STL로", "최적화", "저장" 키워드에 따라 `optimize`·`export`·`save`가 덧붙습니다.
- `.freeland` 스키마: `3dfreeland.freeland/1.0` — name, scene(prompt·preset·seed·environment·stats), entities(위치·회전·스케일·재질·라이선스·page_url·optimized), 실행 명령 로그, consent 상태.
- 제출 JSON 스키마: `3dfreeland.submission/1.0` — title, description, category, creator, license(CC-BY-4.0), consent{agreed, confirmed_by, statement, agreed_at}, source_assets/source_credits(CC BY 4.0 출처), glb{bytes, sha256, triangles}, publication{community_upload_url, steps}. **동의 없이는 생성되지 않습니다**(`publish:true` 또는 `consent.agreed=true`가 없으면 오류).
- Git: 엔진은 토큰 없이 자동 푸시하지 않습니다. `save.git`은 `{repo, branch, message, path, files:[{path, sha256, content}]}` 커밋 페이로드만 만들고, 커밋은 외부 클라이언트(예: GitHub API PUT contents)가 수행합니다.

## 실행 방법

```bash
# Python CLI — 프로젝트 JSON 또는 자연어
python3 command_engine/command_engine.py --project examples/command_engine/projects/medieval-well-plaza.project.json --out-dir out/
python3 command_engine/command_engine.py "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, GLB로 내보내기" --out-dir out/

# Node 예제 / Python 예제 / MCP stdio 클라이언트 예제
node    examples/command_engine/js_ai_commands.mjs --project examples/command_engine/projects/primitive-showcase.project.json
python3 examples/command_engine/python_ai_commands.py
python3 examples/command_engine/mcp_client_commands.py

# MCP 도구 (stdio) / REST (HTTP)
python3 mcp/python/3dfreeland_mcp_server.py --http --port 8787
curl -X POST http://127.0.0.1:8787/api/v1/commands -H 'Content-Type: application/json' \
  -d '{"instruction":"해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, GLB로 내보내기","output_dir":"./out"}'
```

Python에서:

```python
import command_engine as ce
eng = ce.CommandEngine(catalog=json.load(open('api/v1/assets.json')), pack_dir='scene_generator/pack', output_dir='out')
res = eng.run([{"op": "build_scene", "prompt": "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루", "seed": 42},
               {"op": "modify", "target": "last", "material": {"emissive": "#ff7a1a"}},
               {"op": "export", "format": "glb"}, {"op": "save", "name": "my-scene"}])
```

JavaScript에서:

```js
import { CommandEngine } from './command_engine/command_engine.mjs';
const eng = new CommandEngine({ catalog, packIndex, io }); // browser page / Node / Worker
const res = await eng.run([{ op: 'create', shape: 'box', size: [2, 1, 2], color: '#ff8800' },
                           { op: 'export', format: 'glb' }, { op: 'save', name: 'my-scene' }]);
```

## 파일

| 파일 | 내용 |
| --- | --- |
| `command_engine.mjs` | JS 트윈 엔진 (Node·브라우저·Worker, 의존성 0) — `CommandEngine`, `searchCatalog`, `primitiveMesh`, `eulerDegToQuat`, `CommandGlbBuilder` |
| `command_engine.py` | Python 트윈 엔진 (표준 라이브러리만) — 같은 명령 의미, CLI 포함 |
| `tests/test_command_engine.mjs` | JS 단위 테스트 6종 (`node --test`) — 검색·도형/수정/내보내기·배치·장면/최적화/동의 저장·자연어·회전/메시 |
| `tests/test_command_engine.py` | Python 단위 테스트 6종 (`python3 ...`) — 같은 시나리오 |

## 테스트

```bash
node    --test command_engine/tests/test_command_engine.mjs
python3 command_engine/tests/test_command_engine.py
python3 command_engine/tests/test_command_engine.py -v
```
