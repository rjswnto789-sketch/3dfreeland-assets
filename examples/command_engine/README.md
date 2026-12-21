# Open 3D Command Engine — 실행 가능한 외부 AI 연동 예제

외부 AI 에이전트(Claude · Cursor · ChatGPT Actions · 자체 스크립트)가 3DFreeland의 실제 3D 엔진을 **JSON 명령 시퀀스**로 조작해
장면·GLB·OBJ·STL·`.freeland`를 만들어 내는 완성 예제입니다. 모두 로컬에서 외부 AI API 없이 실행됩니다(비용 0원).

## 구성

| 파일 | 설명 |
| --- | --- |
| `projects/medieval-well-plaza.project.json` | 완성 프로젝트 1 — `search` → `build_scene`(중세 마을, seed 42) → `modify`(우물 회전·스케일) → `place`(모닥불) → `modify`(재질 emissive) → `create`(상자·등대기둥·등불) → `optimize`(mobile-game) → `export`(GLB·OBJ) → `save`(+git 페이로드) |
| `projects/primitive-showcase.project.json` | 완성 프로젝트 2 — 기본 도형 6종(`box`·`cylinder`·`sphere`·`torus`·`cone`·`capsule`) + 카탈로그 에셋 `place` → `modify` → `export`(GLB·STL) → `save` |
| `python_ai_commands.py` | Python 예제 — 프로젝트 JSON을 `command_engine/command_engine.py`로 실행 (`--instruction` 자연어 지원) |
| `js_ai_commands.mjs` | Node 예제 — 같은 프로젝트를 `command_engine/command_engine.mjs`로 실행 |
| `mcp_client_commands.py` | MCP stdio 클라이언트 예제 — `mcp/python/3dfreeland_mcp_server.py`를 띄워 `tools/call execute_3d_commands` 로 프로젝트를 실행 (AI 에이전트가 호출하는 것과 같은 경로) |
| `results/` | 위 예제를 실제로 실행한 결과 — `medieval-well-plaza.glb`(텍스처 포함)·`.obj`(+`.mtl`)·`.freeland`, `primitive-showcase.glb`·`.stl`·`.freeland` |

## 실행

```bash
# 저장소 루트에서
python3 examples/command_engine/python_ai_commands.py
python3 examples/command_engine/python_ai_commands.py --project examples/command_engine/projects/primitive-showcase.project.json
python3 examples/command_engine/python_ai_commands.py --instruction "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, GLB로 내보내기"

node    examples/command_engine/js_ai_commands.mjs
node    examples/command_engine/js_ai_commands.mjs --project examples/command_engine/projects/primitive-showcase.project.json

python3 examples/command_engine/mcp_client_commands.py          # MCP stdio → execute_3d_commands
```

결과 파일은 `examples/command_engine/results/` (또는 `--out-dir`)에 저장됩니다.

## MCP 도구로 같은 명령 보내기 (AI 에이전트용)

```json
{
  "name": "execute_3d_commands",
  "arguments": {
    "project": { "name": "medieval-well-plaza", "commands": [ "...projects/medieval-well-plaza.project.json..." ] },
    "output_dir": "./out"
  }
}
```

또는 자연어 한 줄:

```json
{ "instruction": "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, 최적화해서 GLB로 내보내고 저장해" }
```

## 브라우저에서 같은 명령 실행

- 실행기: <https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html>
- URL 파라미터: `?project=<https JSON URL>` · `?cmd=<JSON 문자열>` · `?instruction=<자연어>` · `?auto=1`
- postMessage: `iframe.contentWindow.postMessage({type:'df:command-engine:run', id:1, commands:[...], return_glb:true}, '*')` → `{type:'df:command-engine:result', ...}`

## 공개 등록(동의 기반)

`save` 명령에 `consent: {agreed: true, confirmed_by: "user", statement: "..."}` 를 넣거나 `publish: true`(동의 필수)일 때만
`*.submission.json`(제출 JSON)이 만들어집니다. 동의 없이 `publish: true`를 보내면 오류로 거부됩니다.
브라우저 실행기에서는 **3D 미리보기 확인 + 체크박스 + 동의 버튼**을 누른 사용자 동작으로만 같은 제출 JSON·GLB가 준비되며,
postMessage·URL 경로로는 공개 등록이 차단됩니다. 커뮤니티 업로드(ChatGPT 로그인) → 운영자 검토 → 공개 → `api/v1/assets.json`·MCP 검색(`cm-*`)으로 재노출됩니다.

## 결과 파일 검증 예

```bash
python3 - <<'EOF'
import json, struct
g = open('examples/command_engine/results/medieval-well-plaza.glb','rb').read()
print('GLB magic:', g[:4], 'bytes:', len(g))
f = json.load(open('examples/command_engine/results/medieval-well-plaza.freeland', encoding='utf-8'))
print('freeland schema:', f['schema'], 'entities:', len(f['entities']), 'consent:', f['consent']['publication'])
s = open('examples/command_engine/results/primitive-showcase.stl','rb').read()
print('STL triangles:', struct.unpack('<I', s[80:84])[0], 'bytes:', len(s))
EOF
```
